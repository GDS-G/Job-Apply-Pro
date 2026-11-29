"""Synthetic scheduled multi-page execution. No live providers or applications."""

from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from job_apply_pro.domain.recurring_workflows import DailyWorkflowSchedule
from job_apply_pro.domain.scheduled_applications import (
    ScheduledApplicationApproval,
    ScheduledApplicationPreviewRequest,
    next_application_occurrence,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.scheduled_application_worker import ScheduledApplicationWorker
from job_apply_pro.services.scheduled_applications import ScheduledApplicationService
from job_apply_pro.storage.models import RecurringWorkflowReservationRow
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.scheduled_application_repository import ScheduledApplicationRepository
from test_application_authorization import FixtureData, request
from test_application_authorization import fixture as fixture
from test_application_continuation import native
from test_application_coordinator import Driver


def configured(
    data: FixtureData, **schedule_updates: object
) -> tuple[ScheduledApplicationRepository, UUID]:
    authority, context, sessions = data
    repo = ScheduledApplicationRepository(
        sessions, authority._cipher, runtime_epoch="synthetic-runtime"
    )
    schedule = DailyWorkflowSchedule.model_validate(
        {
            "id": uuid4(),
            "profile_id": UUID(context.profile_id),
            "enabled": True,
            "time_zone": "UTC",
            "hour": 0,
            **schedule_updates,
        }
    )
    repo.save_schedule(schedule, expected_revision=0)
    repo.set_profile_budget(schedule.profile_id, 2, expected_revision=0)
    return repo, schedule.id


def prepared(data: FixtureData):  # type: ignore[no-untyped-def]
    authority, context, _ = data
    grant = authority.create(context, request(context), utc_now())
    repo, schedule = configured(data)
    preview = repo.preview(
        UUID(context.profile_id),
        context.application_id,
        ScheduledApplicationPreviewRequest(
            schedule_id=schedule, authorization_id=grant.id, expected_authorization_revision=1
        ),
        utc_now(),
    )
    scheduled = repo.issue(preview, utc_now())
    driver = Driver(data)
    service = ScheduledApplicationService(repo, Mock(refresh=Mock(return_value=context)), driver)
    return repo, scheduled, service, driver


def test_due_scheduled_authority_crosses_three_real_native_pages(fixture: FixtureData) -> None:
    driver, authority, runtime, authority_service, db = native(fixture)
    try:
        repo, schedule = configured(fixture)
        context = authority.context
        request = ScheduledApplicationPreviewRequest(
            schedule_id=schedule, authorization_id=authority.id, expected_authorization_revision=1
        )
        service = ScheduledApplicationService(repo, authority_service, driver)
        preview = service.preview(UUID(context.profile_id), context.application_id, request)
        scheduled = service.approve(
            UUID(context.profile_id),
            context.application_id,
            ScheduledApplicationApproval(
                **request.model_dump(),
                expected_review_fingerprint=preview.fingerprint,
                confirmation_phrase="AUTHORIZE THIS SCHEDULED APPLICATION",
            ),
        )
        assert runtime.effects == 0
        result = service.run_due(scheduled)
        assert result.report is not None
        assert result.report.reason == "FINAL_REVIEW", result
        assert result.report.verified_steps == 6 and runtime.navigation_count == 3
        assert result.state == "REVIEW_REQUIRED" and result.report.submitted is False
        assert repo.authorities.get(authority.id).revision == 4
        with pytest.raises(RecurringWorkflowConflictError):
            service.run_due(scheduled)
        assert runtime.navigation_count == 3
        with fixture[2]() as session:
            assert (
                session.scalar(select(func.count()).select_from(RecurringWorkflowReservationRow))
                == 1
            )
    finally:
        db.close()


def test_not_due_does_not_construct_service(fixture: FixtureData) -> None:
    repo, grant, _, _ = prepared(fixture)
    factory = Mock()
    worker = ScheduledApplicationWorker(
        repo,
        factory,
        available=lambda: True,
        clock=lambda: grant.preview.occurrence.scheduled_at - timedelta(seconds=1),
    )
    worker.tick()
    factory.assert_not_called()
    assert repo.pending_page() == [grant]


def test_one_application_worker_run_is_consumed_after_restart(fixture: FixtureData) -> None:
    repo, grant, service, driver = prepared(fixture)

    @contextmanager
    def factory() -> Generator[ScheduledApplicationService]:
        yield service

    worker = ScheduledApplicationWorker(repo, factory, available=lambda: True)
    worker.tick()
    worker.after_id = None
    worker.tick()
    assert driver.effects == 3
    assert (
        repo.get(grant.preview.profile_id, grant.preview.application_id, grant.id).report.reason
        == "FINAL_REVIEW"
    )


def test_runtime_epoch_restart_does_not_resume_pending_grants(fixture: FixtureData) -> None:
    repo, grant, _, _ = prepared(fixture)
    restarted = ScheduledApplicationRepository(fixture[2], repo.cipher, runtime_epoch="new-runtime")
    assert restarted.pending_page() == []
    with pytest.raises(RecurringWorkflowConflictError):
        restarted.admit(grant, utc_now())


def test_uncertain_effect_consumes_schedule_and_canonical_reservation(fixture: FixtureData) -> None:
    repo, grant, service, driver = prepared(fixture)
    driver.fail = True
    result = service.run_due(grant)
    assert result.state == "UNCERTAIN" and driver.effects == 1
    assert repo.pending_page() == []
    with pytest.raises(RecurringWorkflowConflictError):
        service.run_due(grant)
    assert driver.effects == 1
    assert repo.authorities.list_steps(grant.preview.authorization.id)[0].state == "UNCERTAIN"


@pytest.mark.parametrize("change", ["schedule", "budget", "authority", "profile"])
def test_changed_pins_never_construct_effect(fixture: FixtureData, change: str) -> None:
    repo, grant, service, driver = prepared(fixture)
    preview = grant.preview
    if change == "schedule":
        repo.save_schedule(
            preview.schedule.policy.model_copy(update={"minute": 1}), expected_revision=1
        )
    elif change == "budget":
        repo.set_profile_budget(preview.profile_id, 3, expected_revision=1)
    elif change == "authority":
        repo.authorities.retire(preview.authorization.id, 1, "REVOKED", utc_now())
    else:
        from job_apply_pro.storage.models import CandidateProfileRow

        with fixture[2]() as db:
            row = db.get(CandidateProfileRow, str(preview.profile_id))
            assert row is not None
            row.status = "ARCHIVED"
            db.commit()
    with pytest.raises((ValueError, RuntimeError)):
        service.run_due(grant)
    assert driver.effects == driver.captures == 0


def test_revoke_during_run_stops_following_steps(fixture: FixtureData) -> None:
    repo, grant, service, driver = prepared(fixture)
    original = driver.perform

    def perform(*args, **kwargs):  # type: ignore[no-untyped-def]
        result = original(*args, **kwargs)
        current = repo.get(grant.preview.profile_id, grant.preview.application_id, grant.id)
        repo.revoke(
            grant.preview.profile_id,
            grant.preview.application_id,
            grant.id,
            current.revision,
            utc_now(),
        )
        return result

    driver.perform = perform
    result = service.run_due(grant)
    assert result.state == "REVOKED" and result.report is not None
    assert result.report.verified_steps == driver.effects == 1
    assert repo.pending_page() == []


def test_pause_during_run_stops_following_steps(fixture: FixtureData) -> None:
    repo, grant, service, driver = prepared(fixture)
    original = driver.perform

    def perform(*args, **kwargs):  # type: ignore[no-untyped-def]
        result = original(*args, **kwargs)
        repo.save_schedule(
            grant.preview.schedule.policy.model_copy(update={"enabled": False}), expected_revision=1
        )
        return result

    driver.perform = perform
    result = service.run_due(grant)
    assert result.state == "BLOCKED" and driver.effects == 1


def test_two_workers_cannot_admit_same_schedule(fixture: FixtureData) -> None:
    repo, grant, _, _ = prepared(fixture)

    def admit() -> bool:
        try:
            repo.admit(grant, utc_now())
            return True
        except RecurringWorkflowConflictError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: admit(), range(2))) == [False, True]
    assert repo.pending_page() == []


def test_old_admitted_record_never_reenters_pending_queue(fixture: FixtureData) -> None:
    repo, grant, _, _ = prepared(fixture)
    admitted, _ = repo.admit(grant, utc_now())
    assert admitted.state == "ADMITTED"
    assert (
        ScheduledApplicationRepository(
            fixture[2], repo.cipher, runtime_epoch=repo.runtime_epoch
        ).pending_page()
        == []
    )
    with pytest.raises(RecurringWorkflowConflictError):
        repo.block_pending(grant, utc_now())


def test_approval_fingerprint_cannot_authorize_changed_review(fixture: FixtureData) -> None:
    repo, grant, service, _ = prepared(fixture)
    preview = grant.preview
    with pytest.raises(RecurringWorkflowConflictError, match="review changed"):
        service.approve(
            preview.profile_id,
            preview.application_id,
            ScheduledApplicationApproval(
                schedule_id=preview.schedule.policy.id,
                authorization_id=preview.authorization.id,
                expected_authorization_revision=1,
                expected_review_fingerprint="0" * 64,
                confirmation_phrase="AUTHORIZE THIS SCHEDULED APPLICATION",
            ),
        )
    assert repo.pending_page() == [grant]


def test_next_occurrence_skips_nonexistent_dst_time() -> None:
    schedule = DailyWorkflowSchedule(
        id=uuid4(),
        profile_id=uuid4(),
        enabled=True,
        time_zone="America/New_York",
        hour=2,
        minute=30,
    )
    occurrence = next_application_occurrence(schedule, datetime(2026, 3, 8, 6, tzinfo=UTC))
    assert occurrence.scheduled_at == datetime(2026, 3, 9, 6, 30, tzinfo=UTC)
