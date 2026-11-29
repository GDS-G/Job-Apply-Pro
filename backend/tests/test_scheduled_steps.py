from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from job_apply_pro.domain.full_application_execution import FullApplicationStepApproval
from job_apply_pro.domain.recurring_workflows import DailyWorkflowSchedule
from job_apply_pro.domain.scheduled_steps import ScheduledStepCommand, ScheduledStepGrantRequest
from job_apply_pro.services.scheduled_steps import ScheduledStepService
from job_apply_pro.storage.database import Base
from job_apply_pro.storage.models import (
    ApplicationRow,
    CandidateProfileRow,
    JobDiscoverySnapshotRow,
    JobRow,
    RecurringWorkflowReservationRow,
    ScheduledStepAttemptRow,
    SupervisedPortalRunRow,
)
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.scheduled_step_repository import ScheduledStepRepository
from test_full_application_execution import build_step

NOW = datetime(2026, 11, 5, 12, tzinfo=UTC)
PROFILE = UUID(int=1)
SCHEDULE = UUID(int=2)
SOURCE = "a" * 64


@pytest.fixture
def engine(tmp_path: Path) -> Generator[Engine]:
    result = create_engine(
        f"sqlite:///{(tmp_path / 'steps.sqlite').as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 10},
    )
    Base.metadata.create_all(result)
    with Session(result) as session:
        session.add(
            CandidateProfileRow(
                id=str(PROFILE),
                display_name="Synthetic",
                encrypted_contact="fixture",
                status="ACTIVE",
                created_at=NOW,
                updated_at=NOW,
            )
        )
        session.add(
            JobRow(
                id="job",
                source="LINKEDIN",
                external_id="123",
                employer="Synthetic",
                title="Test",
                source_url="https://www.linkedin.com/jobs/view/123",
                description_hash="d" * 64,
                discovered_at=NOW,
            )
        )
        session.add(
            JobDiscoverySnapshotRow(
                job_id="job", review_fingerprint=SOURCE, review_json={}, created_at=NOW
            )
        )
        session.add(
            ApplicationRow(
                id="application",
                workflow_id="workflow",
                profile_id=str(PROFILE),
                job_id="job",
                state="DRAFT",
                created_at=NOW,
                updated_at=NOW,
            )
        )
        session.add(
            SupervisedPortalRunRow(
                id="run",
                portal="LINKEDIN",
                workflow_id="workflow",
                browser_session_id="session",
                state="AWAITING_USER",
                current_url="https://www.linkedin.com/jobs/apply",
                allowed_origins_json=["https://www.linkedin.com"],
                page_fingerprint="page",
                current_match_json=None,
                disposition="USER_ACTION_REQUIRED",
                intervention_reasons_json=["USER_TAKEOVER"],
                created_at=NOW,
                updated_at=NOW,
            )
        )
        session.commit()
    yield result
    result.dispose()


def repository(engine: Engine) -> ScheduledStepRepository:
    return ScheduledStepRepository(sessionmaker(bind=engine, expire_on_commit=False))


def configured(engine: Engine) -> ScheduledStepRepository:
    repo = repository(engine)
    repo.save_schedule(
        DailyWorkflowSchedule(
            id=SCHEDULE, profile_id=PROFILE, enabled=True, time_zone="UTC", hour=8
        ),
        expected_revision=0,
    )
    repo.set_profile_budget(PROFILE, 1, expected_revision=0)
    return repo


def request(approval: FullApplicationStepApproval | None = None) -> ScheduledStepGrantRequest:
    if approval is None:
        _, approval, _ = build_step()
    return ScheduledStepGrantRequest(
        id=uuid4(),
        profile_id=PROFILE,
        schedule_id=SCHEDULE,
        schedule_revision=1,
        budget_revision=1,
        source_review_fingerprint=SOURCE,
        approval=approval,
        expires_at=NOW + timedelta(days=1),
        confirmation_phrase="AUTHORIZE THIS SCHEDULED STEP",
    )


def test_single_use_and_two_distinct_fields_charge_job_once(engine: Engine) -> None:
    repo = configured(engine)
    first = repo.issue(request(), NOW)
    _, owner, admitted = repo.admit(PROFILE, first.request.id, 1, NOW)
    repo.complete(
        PROFILE, owner, admitted.model_copy(update={"status": "VERIFIED_CAPTURE_REQUIRED"})
    )
    with pytest.raises(RecurringWorkflowConflictError, match="already admitted"):
        repo.admit(PROFILE, first.request.id, 1, NOW)
    second_request = request(first.request.approval.model_copy(update={"control_key": "second"}))
    second = repo.issue(second_request, NOW)
    repo.admit(PROFILE, second.request.id, 1, NOW)
    with Session(engine) as session:
        assert (
            session.scalar(select(func.count()).select_from(RecurringWorkflowReservationRow)) == 1
        )
        assert session.scalar(select(func.count()).select_from(ScheduledStepAttemptRow)) == 2


@pytest.mark.parametrize("state", ["ADMITTED", "UNCERTAIN", "BLOCKED"])
def test_unverified_previous_step_blocks_new_grant_dispatch(engine: Engine, state: str) -> None:
    repo = configured(engine)
    first = repo.issue(request(), NOW)
    _, owner, admitted = repo.admit(PROFILE, first.request.id, 1, NOW)
    if state != "ADMITTED":
        repo.complete(PROFILE, owner, admitted.model_copy(update={"status": state}))
    second = repo.issue(
        request(first.request.approval.model_copy(update={"control_key": "second"})), NOW
    )
    with pytest.raises(RecurringWorkflowConflictError, match="reconcile"):
        repo.admit(PROFILE, second.request.id, 1, NOW)


def test_changed_budget_revocation_expiry_and_profile_scope(engine: Engine) -> None:
    repo = configured(engine)
    grant = repo.issue(request(), NOW)
    with pytest.raises(LookupError):
        repo.admit(UUID(int=99), grant.request.id, 1, NOW)
    with pytest.raises(RecurringWorkflowConflictError):
        repo.admit(PROFILE, grant.request.id, 2, NOW)
    with pytest.raises(RecurringWorkflowConflictError):
        repo.admit(PROFILE, grant.request.id, 1, NOW + timedelta(days=2))
    repo.set_profile_budget(PROFILE, 1, expected_revision=1)
    with pytest.raises(RecurringWorkflowConflictError, match="Budget"):
        repo.admit(PROFILE, grant.request.id, 1, NOW)
    revoked = repo.revoke(PROFILE, grant.request.id, 1)
    assert revoked.revoked and revoked.revision == 2
    with pytest.raises(RecurringWorkflowConflictError):
        repo.admit(PROFILE, grant.request.id, 2, NOW)


def test_source_mutation_and_not_due_are_denied(engine: Engine) -> None:
    repo = configured(engine)
    grant = repo.issue(request(), NOW)
    with pytest.raises(RecurringWorkflowConflictError, match="not due"):
        repo.admit(PROFILE, grant.request.id, 1, NOW.replace(hour=7))
    with Session(engine) as session:
        source = session.get(JobDiscoverySnapshotRow, "job")
        assert source is not None
        source.review_fingerprint = "b" * 64
        session.commit()
    with pytest.raises(RecurringWorkflowConflictError, match="source"):
        repo.admit(PROFILE, grant.request.id, 1, NOW)


def test_concurrent_dispatch_admits_only_once(engine: Engine) -> None:
    repo = configured(engine)
    grant = repo.issue(request(), NOW)

    def attempt() -> bool:
        try:
            repository(engine).admit(PROFILE, grant.request.id, 1, NOW)
            return True
        except RecurringWorkflowConflictError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: attempt(), range(2))) == [False, True]


def test_real_exact_executor_is_called_without_fabricating_approval(engine: Engine) -> None:
    repo = configured(engine)
    executor, approval, mocks = build_step()
    service = ScheduledStepService(repo, mocks["supervised"], executor)
    grant = service.issue(PROFILE, request(approval), NOW)
    report = service.run_due(
        PROFILE, ScheduledStepCommand(grant_id=grant.request.id, expected_revision=1), NOW
    )
    assert report.status == "VERIFIED_CAPTURE_REQUIRED"
    assert not report.submission_attempted and not report.submission_confirmed
    mocks["fields"].execute.assert_called_once_with(approval.run_id, approval.field_approval)
    assert repository(engine).reports(PROFILE) == [report]


@pytest.mark.parametrize("reason", ["LOGIN", "CAPTCHA", "LEGAL_ATTESTATION", "ASSESSMENT"])
def test_interventions_never_invoke_executor(engine: Engine, reason: str) -> None:
    repo = configured(engine)
    executor, approval, mocks = build_step()
    service = ScheduledStepService(repo, mocks["supervised"], executor)
    grant = repo.issue(request(approval), NOW)
    mocks["supervised"].get.return_value = mocks["supervised"].get.return_value.model_copy(
        update={"intervention_reasons": [reason]}
    )
    with pytest.raises(RecurringWorkflowConflictError, match="intervention"):
        service.run_due(
            PROFILE, ScheduledStepCommand(grant_id=grant.request.id, expected_revision=1), NOW
        )
    mocks["fields"].execute.assert_not_called()


def test_unknown_execution_is_durable_and_never_retried(engine: Engine) -> None:
    repo = configured(engine)
    _, approval, mocks = build_step()
    executor = Mock()
    executor.execute.side_effect = TimeoutError("unknown native effect")
    service = ScheduledStepService(repo, mocks["supervised"], executor)
    grant = service.issue(PROFILE, request(approval), NOW)
    command = ScheduledStepCommand(grant_id=grant.request.id, expected_revision=1)
    assert service.run_due(PROFILE, command, NOW).status == "UNCERTAIN"
    with pytest.raises(RecurringWorkflowConflictError):
        service.run_due(PROFILE, command, NOW)
    executor.execute.assert_called_once_with(approval)


def test_grant_cannot_authorize_submission() -> None:
    data = request().model_dump()
    data["approval"]["action"] = "FINAL_SUBMISSION_GATE"
    with pytest.raises(ValidationError):
        ScheduledStepGrantRequest.model_validate(data)


def test_different_application_cannot_reuse_canonical_reservation(engine: Engine) -> None:
    repo = configured(engine)
    first = repo.issue(request(), NOW)
    _, owner, admitted = repo.admit(PROFILE, first.request.id, 1, NOW)
    repo.complete(
        PROFILE, owner, admitted.model_copy(update={"status": "VERIFIED_CAPTURE_REQUIRED"})
    )
    with Session(engine) as session:
        session.add(
            ApplicationRow(
                id="other",
                workflow_id="workflow-other",
                profile_id=str(PROFILE),
                job_id="job",
                state="DRAFT",
                created_at=NOW,
                updated_at=NOW,
            )
        )
        session.commit()
    with Session(engine) as session:
        run = session.get(SupervisedPortalRunRow, "run")
        assert run is not None
        run.workflow_id = "workflow-other"
        session.commit()
    grant = repo.issue(
        request(
            first.request.approval.model_copy(
                update={"application_id": "other", "control_key": "second"}
            )
        ),
        NOW,
    )
    with pytest.raises(RecurringWorkflowConflictError, match="another application"):
        repo.admit(PROFILE, grant.request.id, 1, NOW)


def test_same_control_same_page_cannot_be_regranted(engine: Engine) -> None:
    repo = configured(engine)
    first = repo.issue(request(), NOW)
    _, owner, admitted = repo.admit(PROFILE, first.request.id, 1, NOW)
    repo.complete(
        PROFILE, owner, admitted.model_copy(update={"status": "VERIFIED_CAPTURE_REQUIRED"})
    )
    duplicate = repo.issue(request(first.request.approval), NOW)
    with pytest.raises(RecurringWorkflowConflictError, match="reconcile"):
        repo.admit(PROFILE, duplicate.request.id, 1, NOW)


def test_restart_preserves_attempt_and_owner_fencing(engine: Engine) -> None:
    repo = configured(engine)
    first = repo.issue(request(), NOW)
    _, owner, admitted = repo.admit(PROFILE, first.request.id, 1, NOW)
    restarted = repository(engine)
    with pytest.raises(RecurringWorkflowConflictError):
        restarted.admit(PROFILE, first.request.id, 1, NOW)
    with pytest.raises(RecurringWorkflowConflictError, match="ownership"):
        restarted.complete(PROFILE, "wrong", admitted.model_copy(update={"status": "UNCERTAIN"}))
    restarted.complete(PROFILE, owner, admitted.model_copy(update={"status": "UNCERTAIN"}))
    assert restarted.reports(PROFILE)[0].status == "UNCERTAIN"


def test_context_and_authenticated_routes(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from job_apply_pro.api.routes.scheduled_steps import get_service
    from job_apply_pro.config import get_settings
    from job_apply_pro.main import create_app

    repo = configured(engine)
    executor, _, mocks = build_step()
    service = ScheduledStepService(repo, mocks["supervised"], executor)
    monkeypatch.setenv("JAP_API_TOKEN", "scheduled-test")
    get_settings.cache_clear()
    try:
        app = create_app()
        app.dependency_overrides[get_service] = lambda: service
        client = TestClient(app)
        base = f"/api/v1/scheduled-steps/profiles/{PROFILE}"
        assert client.get(base + "/grants").status_code == 401
        assert client.post(base + "/run-due", json={}).status_code == 401
        client.headers["X-Job-Apply-Pro-Token"] = "scheduled-test"
        context = client.get("/api/v1/scheduled-steps/applications/application/context")
        assert context.status_code == 200
        assert context.json()["source_review_fingerprint"] == SOURCE
        assert context.json()["profile_id"] == str(PROFILE)
        assert context.json()["configuration"]["budget"]["revision"] == 1
        # Expiry must be relative to the actual endpoint clock.
        native_request = request().model_copy(
            update={"expires_at": datetime.now(UTC) + timedelta(days=1)}
        )
        response = client.post(base + "/grants", json=native_request.model_dump(mode="json"))
        assert response.status_code == 200
        grant_id = response.json()["request"]["id"]
        assert len(client.get(base + "/grants").json()) == 1
        assert client.post(
            base + "/revoke", json={"grant_id": grant_id, "expected_revision": 1}
        ).json()["revoked"]
        assert (
            client.post(
                base + "/run-due", json={"grant_id": grant_id, "expected_revision": 1}
            ).status_code
            == 409
        )
        mocks["fields"].execute.assert_not_called()
    finally:
        get_settings.cache_clear()


def test_taken_over_real_supervised_preview_can_issue_grant(engine: Engine) -> None:
    from job_apply_pro.domain.portals import PortalInterventionReason
    from test_application_routing import field, next_button, observation, service_fixture

    repo = configured(engine)
    executor, approval, _ = build_step()
    current = observation(
        "https://www.linkedin.com/jobs/apply",
        page_type="APPLICATION_FORM",
        controls=[field(), next_button()],
    )
    supervised, run_repository, browser = service_fixture(current)
    run_repository.get.return_value = run_repository.get.return_value.model_copy(
        update={"intervention_reasons": [PortalInterventionReason.USER_TAKEOVER]}
    )
    service = ScheduledStepService(repo, supervised, executor)
    grant = service.issue(PROFILE, request(approval), NOW)
    assert grant.revision == 1
    browser.execute_action.assert_not_called()


def test_archived_candidate_cannot_issue_or_admit(engine: Engine) -> None:
    repo = configured(engine)
    grant = repo.issue(request(), NOW)
    with Session(engine) as session:
        profile = session.get(CandidateProfileRow, str(PROFILE))
        assert profile is not None
        profile.status = "ARCHIVED"
        session.commit()
    with pytest.raises(RecurringWorkflowConflictError, match="not active"):
        repo.admit(PROFILE, grant.request.id, 1, NOW)
    with pytest.raises(RecurringWorkflowConflictError, match="not active"):
        repo.issue(request(), NOW)


def test_foreign_run_rejected_before_budget_reservation(engine: Engine) -> None:
    repo = configured(engine)
    grant = repo.issue(request(), NOW)
    with Session(engine) as session:
        run = session.get(SupervisedPortalRunRow, "run")
        assert run is not None
        run.workflow_id = "foreign-workflow"
        session.commit()
    with pytest.raises(RecurringWorkflowConflictError, match="workflow"):
        repo.admit(PROFILE, grant.request.id, 1, NOW)
    with pytest.raises(RecurringWorkflowConflictError, match="workflow"):
        repo.issue(request(), NOW)
    with Session(engine) as session:
        assert (
            session.scalar(select(func.count()).select_from(RecurringWorkflowReservationRow)) == 0
        )
