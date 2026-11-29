from collections.abc import Generator
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import Mock

import pytest
from sqlalchemy.engine import Engine

from job_apply_pro.domain.scheduled_steps import ScheduledStepPollingUpdate
from job_apply_pro.services.scheduled_step_polling import ScheduledStepPollingControl
from job_apply_pro.services.scheduled_step_worker import ScheduledStepWorker
from job_apply_pro.services.scheduled_steps import ScheduledStepService
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from test_full_application_execution import build_step
from test_scheduled_steps import NOW, PROFILE, configured, request
from test_scheduled_steps import engine as engine


def worker_for(engine: Engine) -> tuple[ScheduledStepWorker, dict[str, Mock]]:
    repo = configured(engine)
    executor, _, mocks = build_step()

    @contextmanager
    def factory() -> Generator[ScheduledStepService]:
        yield ScheduledStepService(repo, mocks["supervised"], executor)

    control = ScheduledStepPollingControl(lambda: True)
    control.update(
        ScheduledStepPollingUpdate(
            enabled=True, expected_revision=1, confirmation_phrase="ENABLE SCHEDULED STEP POLLING"
        )
    )
    return ScheduledStepWorker(repo, factory, control), mocks


def test_tick_executes_once_then_restart_does_not_retry(engine: Engine) -> None:
    worker, mocks = worker_for(engine)
    worker.repository.issue(request(), NOW)
    worker.tick(NOW)
    worker.tick(NOW)
    worker.after_id = None
    worker.tick(NOW)
    assert mocks["fields"].execute.call_count == 1
    assert worker.repository.reports(PROFILE)[0].status == "VERIFIED_CAPTURE_REQUIRED"


def test_not_due_never_constructs_executor_or_consumes_grant(engine: Engine) -> None:
    worker, mocks = worker_for(engine)
    grant = worker.repository.issue(request(), NOW.replace(hour=6))
    worker.tick(NOW.replace(hour=7))
    mocks["fields"].execute.assert_not_called()
    assert not worker.repository.get_grant(PROFILE, grant.request.id).revoked
    assert worker.repository.reports(PROFILE) == []


def test_intervention_retires_with_visible_reason_without_attempt(engine: Engine) -> None:
    worker, mocks = worker_for(engine)
    grant = worker.repository.issue(request(), NOW)
    mocks["supervised"].get.return_value = mocks["supervised"].get.return_value.model_copy(
        update={"intervention_reasons": ["CAPTCHA"]}
    )
    worker.tick(NOW)
    retired = worker.repository.get_grant(PROFILE, grant.request.id)
    assert retired.revoked and retired.retirement_reason == "INTERVENTION_REQUIRED"
    assert retired.revision == 2
    assert worker.repository.reports(PROFILE) == []
    mocks["fields"].execute.assert_not_called()


def test_expiry_retirement_and_consumed_fence(engine: Engine) -> None:
    worker, mocks = worker_for(engine)
    grant = worker.repository.issue(request(), NOW)
    worker.tick(NOW + timedelta(days=2))
    assert worker.repository.get_grant(PROFILE, grant.request.id).retirement_reason == "EXPIRED"
    mocks["fields"].execute.assert_not_called()
    active = worker.repository.issue(request(), NOW)
    worker.repository.admit(PROFILE, active.request.id, 1, NOW)
    with pytest.raises(RecurringWorkflowConflictError, match="Consumed"):
        worker.repository.retire(PROFILE, active.request.id, 1, "STALE_CONTEXT")


def test_pending_scan_pages_without_starving_later_grants(engine: Engine) -> None:
    worker, _ = worker_for(engine)
    for _ in range(3):
        worker.repository.issue(request(), NOW)
    first = worker.repository.pending_page(limit=2)
    second = worker.repository.pending_page(str(first[-1].request.id), limit=2)
    assert len(first) == 2 and len(second) == 1
    assert {g.request.id for g in first}.isdisjoint({g.request.id for g in second})


def test_disabled_tick_does_not_read_repository_or_construct_service() -> None:
    repo = Mock()
    factory = Mock()
    control = ScheduledStepPollingControl(lambda: True)
    worker = ScheduledStepWorker(repo, factory, control)
    worker.tick(NOW)
    repo.pending_page.assert_not_called()
    factory.assert_not_called()


def test_disable_between_preflight_and_admission_fences_effect(engine: Engine) -> None:
    worker, mocks = worker_for(engine)
    grant = worker.repository.issue(request(), NOW)
    original = mocks["supervised"].review_full_application_form.return_value

    def disable(*args: object, **kwargs: object) -> object:
        status = worker.control.status()
        worker.control.update(
            ScheduledStepPollingUpdate(
                enabled=False,
                expected_revision=status.revision,
                confirmation_phrase="DISABLE SCHEDULED STEP POLLING",
            )
        )
        return original

    mocks["supervised"].review_full_application_form.side_effect = disable
    worker.tick(NOW)
    mocks["fields"].execute.assert_not_called()
    assert worker.repository.reports(PROFILE) == []
    assert not worker.repository.get_grant(PROFILE, grant.request.id).revoked


def test_disable_reports_and_drains_inflight_operation() -> None:
    control = ScheduledStepPollingControl(lambda: True)
    enabled = control.update(
        ScheduledStepPollingUpdate(
            enabled=True, expected_revision=1, confirmation_phrase="ENABLE SCHEDULED STEP POLLING"
        )
    )
    assert control.admit(enabled.revision, lambda: "admitted") == "admitted"
    disabled = control.update(
        ScheduledStepPollingUpdate(
            enabled=False,
            expected_revision=enabled.revision,
            confirmation_phrase="DISABLE SCHEDULED STEP POLLING",
        )
    )
    assert not disabled.enabled and disabled.active_step_count == 1
    control.finished()
    assert control.status().active_step_count == 0
    with pytest.raises(RecurringWorkflowConflictError):
        control.update(
            ScheduledStepPollingUpdate(
                enabled=True,
                expected_revision=1,
                confirmation_phrase="ENABLE SCHEDULED STEP POLLING",
            )
        )


def test_loop_stop_drains_tick_without_cancelling_effect() -> None:
    import asyncio
    from threading import Event

    from job_apply_pro.services.scheduled_step_worker import run_scheduled_step_worker

    started = Event()
    finish = Event()
    worker = Mock()

    def tick() -> None:
        started.set()
        assert finish.wait(5)

    worker.tick.side_effect = tick

    async def scenario() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(run_scheduled_step_worker(worker, stop, interval_seconds=0.01))
        assert await asyncio.to_thread(started.wait, 5)
        stop.set()
        await asyncio.sleep(0.01)
        assert not task.done()
        finish.set()
        await task
        assert worker.tick.call_count == 1

    asyncio.run(scenario())


def test_error_in_one_grant_does_not_starve_next(engine: Engine) -> None:
    worker, mocks = worker_for(engine)
    worker.repository.issue(request(), NOW)
    worker.repository.issue(request(), NOW)
    plan = mocks["supervised"].review_full_application_form.return_value
    mocks["supervised"].review_full_application_form.side_effect = [
        TimeoutError("temporary"),
        plan,
        plan,
        plan,
    ]
    worker.tick(NOW)
    assert mocks["fields"].execute.call_count == 1
    assert worker.control.status().last_error is not None


def test_polling_enable_requires_available_flags() -> None:
    control = ScheduledStepPollingControl(lambda: False)
    with pytest.raises(RecurringWorkflowConflictError, match="unavailable"):
        control.update(
            ScheduledStepPollingUpdate(
                enabled=True,
                expected_revision=1,
                confirmation_phrase="ENABLE SCHEDULED STEP POLLING",
            )
        )
    assert not control.status().enabled


def test_polling_api_is_authenticated_and_confirmation_is_state_bound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient

    from job_apply_pro.api.scheduled_step_runtime import polling_control
    from job_apply_pro.config import get_settings
    from job_apply_pro.main import create_app

    monkeypatch.setenv("JAP_API_TOKEN", "polling-test")
    monkeypatch.setenv("JAP_AUTOMATION_ENABLED", "true")
    monkeypatch.setenv("JAP_SUPERVISED_PORTAL_ENABLED", "true")
    monkeypatch.setenv("JAP_SUPERVISED_FIELD_EXECUTION_ENABLED", "true")
    monkeypatch.setenv("JAP_SUPERVISED_PORTAL_ALLOWLIST", "LINKEDIN")
    get_settings.cache_clear()
    polling_control.stop()
    try:
        client = TestClient(create_app())
        path = "/api/v1/scheduled-steps/polling"
        assert client.get(path).status_code == 401
        assert client.post(path, json={}).status_code == 401
        client.headers["X-Job-Apply-Pro-Token"] = "polling-test"
        status = client.get(path).json()
        assert not status["enabled"] and status["available"]
        assert status["requires_open_app"] and not status["final_submission_supported"]
        command = {
            "enabled": True,
            "expected_revision": status["revision"],
            "confirmation_phrase": "ENABLE SCHEDULED STEP POLLING",
        }
        assert (
            client.post(
                path, json={**command, "confirmation_phrase": "DISABLE SCHEDULED STEP POLLING"}
            ).status_code
            == 422
        )
        enabled = client.post(path, json=command)
        assert enabled.status_code == 200 and enabled.json()["enabled"]
        assert client.post(path, json=command).status_code == 409
    finally:
        polling_control.stop()
        get_settings.cache_clear()


@pytest.mark.parametrize("method", ["get_schedule", "profile_budget"])
def test_precheck_failure_does_not_skip_other_grants(engine: Engine, method: str) -> None:
    worker, mocks = worker_for(engine)
    worker.repository.issue(request(), NOW)
    worker.repository.issue(request(), NOW)
    original = getattr(worker.repository, method)
    calls = 0

    def fail_once(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("synthetic candidate read failure")
        return original(*args, **kwargs)

    setattr(worker.repository, method, fail_once)
    worker.tick(NOW)
    assert mocks["fields"].execute.call_count == 1
    assert worker.control.status().last_error is not None


def test_tick_rechecks_wall_clock_for_each_pending_grant(engine: Engine) -> None:
    worker, _mocks = worker_for(engine)
    worker.repository.issue(request(), NOW)
    worker.repository.issue(request(), NOW)
    due, expired = worker.repository.pending_page()
    moments = iter([NOW, NOW + timedelta(days=2)])
    worker.clock = lambda: next(moments)

    @contextmanager
    def factory() -> Generator[ScheduledStepService]:
        executor, _, fixtures = build_step()
        yield ScheduledStepService(
            worker.repository, fixtures["supervised"], executor, clock=lambda: NOW
        )

    worker.service_factory = factory
    worker.tick()
    assert worker.repository.reports(PROFILE)[0].grant_id == due.request.id
    assert worker.repository.get_grant(PROFILE, expired.request.id).retirement_reason == "EXPIRED"
    assert len(worker.repository.reports(PROFILE)) == 1


def test_admission_rechecks_time_after_slow_preflight(engine: Engine) -> None:
    worker, _mocks = worker_for(engine)
    grant = worker.repository.issue(request(), NOW)
    executor, _, fixtures = build_step()
    clock = Mock(return_value=NOW + timedelta(days=2))
    service = ScheduledStepService(worker.repository, fixtures["supervised"], executor, clock=clock)
    from job_apply_pro.domain.scheduled_steps import ScheduledStepCommand

    with pytest.raises(RecurringWorkflowConflictError, match="expired"):
        service.run_due(
            PROFILE, ScheduledStepCommand(grant_id=grant.request.id, expected_revision=1)
        )
    clock.assert_called_once()
    fixtures["fields"].execute.assert_not_called()
    assert worker.repository.reports(PROFILE) == []
