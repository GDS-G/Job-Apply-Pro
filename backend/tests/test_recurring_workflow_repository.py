import hashlib
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier
from uuid import UUID

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from job_apply_pro.domain.recurring_workflows import (
    DailyWorkflowSchedule,
    OfflineFixtureJob,
    OfflineFixtureResult,
    OfflineRunSummary,
    PlannedOccurrence,
    ReviewDecision,
    RunStatus,
    latest_due_occurrence,
)
from job_apply_pro.services.recurring_workflows import (
    DispatchAdmission,
    OfflineRecurringWorkflowRunner,
    RunDisposition,
)
from job_apply_pro.storage.database import Base
from job_apply_pro.storage.models import (
    CandidateProfileRow,
    RecurringWorkflowOccurrenceRow,
    RecurringWorkflowReservationRow,
)
from job_apply_pro.storage.recurring_workflow_repository import (
    RecurringWorkflowConflictError,
    RecurringWorkflowRepository,
)

PROFILE = UUID(int=1)
OTHER = UUID(int=2)
SCHEDULE = UUID(int=3)
NOW = datetime(2026, 10, 22, 12, tzinfo=UTC)
IDENTITY = hashlib.sha256(b"canonical fixture job").hexdigest()


def policy(**changes: object) -> DailyWorkflowSchedule:
    return DailyWorkflowSchedule.model_validate(
        {
            "id": SCHEDULE,
            "profile_id": PROFILE,
            "enabled": True,
            "time_zone": "UTC",
            "hour": 8,
            **changes,
        }
    )


def due(schedule: DailyWorkflowSchedule, now: datetime = NOW) -> PlannedOccurrence:
    result = latest_due_occurrence(schedule, now)
    assert result is not None
    return result


def make_engine(path: Path) -> Engine:
    engine = create_engine(f"sqlite:///{path.as_posix()}", connect_args={"timeout": 10})

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection: object, _record: object) -> None:
        cursor = connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


@pytest.fixture
def database(tmp_path: Path) -> Generator[Engine]:
    engine = make_engine(tmp_path / "synthetic-scheduling.sqlite")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        for profile in (PROFILE, OTHER):
            session.add(
                CandidateProfileRow(
                    id=str(profile),
                    display_name="Synthetic profile",
                    encrypted_contact="invalid fixture ciphertext",
                    status="ACTIVE",
                    created_at=NOW,
                    updated_at=NOW,
                )
            )
        session.commit()
    yield engine
    engine.dispose()


def repo(engine: Engine) -> RecurringWorkflowRepository:
    return RecurringWorkflowRepository(sessionmaker(bind=engine, expire_on_commit=False))


def configured(engine: Engine, *, cap: int = 2) -> RecurringWorkflowRepository:
    repository = repo(engine)
    repository.save_schedule(policy(), expected_revision=0)
    repository.set_profile_budget(PROFILE, cap, expected_revision=0)
    return repository


def test_persisted_configuration_metadata_and_zero_default_budget(database: Engine) -> None:
    repository = repo(database)
    saved = repository.save_schedule(policy(enabled=False), expected_revision=0)
    assert saved.revision == 1 and not saved.policy.enabled
    assert repository.profile_budget(PROFILE) is None
    repository.set_profile_budget(PROFILE, 0, expected_revision=0)
    fresh = repo(database)
    assert fresh.get_schedule(PROFILE, SCHEDULE) == saved
    assert fresh.get_schedule(OTHER, SCHEDULE) is None
    assert fresh.profile_budget(PROFILE).max_dispatches_per_utc_day == 0  # type: ignore[union-attr]


def test_configuration_revision_and_profile_are_fenced(database: Engine) -> None:
    repository = configured(database)
    repository.save_schedule(policy(hour=9), expected_revision=1)
    with pytest.raises(RecurringWorkflowConflictError, match="changed"):
        repository.save_schedule(policy(), expected_revision=1)
    with pytest.raises(RecurringWorkflowConflictError, match="changed"):
        repository.save_schedule(policy(profile_id=OTHER), expected_revision=2)
    with pytest.raises(RecurringWorkflowConflictError, match="changed"):
        repository.set_profile_budget(PROFILE, 9, expected_revision=0)
    with pytest.raises(LookupError):
        repository.save_schedule(policy(profile_id=UUID(int=99)), expected_revision=0)


def test_concurrent_occurrence_claim_has_exactly_one_owner(database: Engine) -> None:
    repository = configured(database)
    occurrence = due(policy())
    barrier = Barrier(2)

    def claim() -> str | None:
        barrier.wait()
        return repository.claim_occurrence(occurrence).owner_token

    with ThreadPoolExecutor(max_workers=2) as pool:
        owners = list(pool.map(lambda _: claim(), range(2)))
    assert sum(owner is not None for owner in owners) == 1
    with Session(database) as session:
        assert session.scalar(select(func.count()).select_from(RecurringWorkflowOccurrenceRow)) == 1


@pytest.mark.parametrize("same_identity", [False, True])
def test_concurrent_cross_schedule_reservations_share_budget_and_dedup(
    database: Engine, same_identity: bool
) -> None:
    repository = configured(database, cap=1 if not same_identity else 10)
    second = policy(id=UUID(int=4))
    repository.save_schedule(second, expected_revision=0)
    occurrences = (due(policy()), due(second))
    owners = [repository.claim_occurrence(item).owner_token for item in occurrences]
    barrier = Barrier(2)

    def reserve(index: int) -> DispatchAdmission:
        barrier.wait()
        identity = IDENTITY if same_identity or index == 0 else "a" * 64
        owner = owners[index]
        assert owner is not None
        return repository.reserve_dispatch(occurrences[index].id, owner, PROFILE, identity, NOW, 1)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = set(pool.map(reserve, range(2)))
    assert results == {
        DispatchAdmission.RESERVED,
        DispatchAdmission.DUPLICATE if same_identity else DispatchAdmission.DAILY_CAP,
    }
    with Session(database) as session:
        assert (
            session.scalar(select(func.count()).select_from(RecurringWorkflowReservationRow)) == 1
        )


def test_pause_after_claim_prevents_dispatch(database: Engine) -> None:
    repository = configured(database)
    occurrence = due(policy())
    owner = repository.claim_occurrence(occurrence).owner_token
    assert owner is not None
    repository.save_schedule(policy(enabled=False), expected_revision=1)
    with pytest.raises(RecurringWorkflowConflictError, match="paused or changed"):
        repository.reserve_dispatch(occurrence.id, owner, PROFILE, IDENTITY, NOW, 1)


def test_budget_revision_change_blocks_stale_admission(database: Engine) -> None:
    repository = configured(database)
    occurrence = due(policy())
    owner = repository.claim_occurrence(occurrence).owner_token
    assert owner is not None
    repository.set_profile_budget(PROFILE, 0, expected_revision=1)
    assert (
        repository.reserve_dispatch(occurrence.id, owner, PROFILE, IDENTITY, NOW, 1)
        is DispatchAdmission.BUDGET_CHANGED
    )
    assert (
        repository.reserve_dispatch(occurrence.id, owner, PROFILE, IDENTITY, NOW, 2)
        is DispatchAdmission.DAILY_CAP
    )


def test_same_canonical_job_has_independent_profile_budget_and_reservation(
    database: Engine,
) -> None:
    repository = configured(database, cap=1)
    second = policy(id=UUID(int=5), profile_id=OTHER)
    repository.save_schedule(second, expected_revision=0)
    repository.set_profile_budget(OTHER, 1, expected_revision=0)
    for schedule in (policy(), second):
        occurrence = due(schedule)
        owner = repository.claim_occurrence(occurrence).owner_token
        assert owner is not None
        assert (
            repository.reserve_dispatch(occurrence.id, owner, schedule.profile_id, IDENTITY, NOW, 1)
            is DispatchAdmission.RESERVED
        )
    with Session(database) as session:
        assert (
            session.scalar(select(func.count()).select_from(RecurringWorkflowReservationRow)) == 2
        )


def test_owner_scope_and_completed_claim_are_fenced(database: Engine) -> None:
    repository = configured(database)
    occurrence = due(policy())
    owner = repository.claim_occurrence(occurrence).owner_token
    assert owner is not None
    for wrong_owner, profile in (("stale", PROFILE), (owner, OTHER)):
        with pytest.raises(RecurringWorkflowConflictError, match="ownership"):
            repository.reserve_dispatch(occurrence.id, wrong_owner, profile, IDENTITY, NOW, 1)
    summary = OfflineRunSummary(occurrence=occurrence, observed_at=NOW, status=RunStatus.COMPLETED)
    assert not repository.complete_occurrence(occurrence.id, "stale", summary)
    assert repository.complete_occurrence(occurrence.id, owner, summary)
    assert not repository.complete_occurrence(occurrence.id, owner, summary)
    with pytest.raises(RecurringWorkflowConflictError, match="ownership"):
        repository.reserve_dispatch(occurrence.id, owner, PROFILE, IDENTITY, NOW, 1)


def test_claim_rejects_wrong_identity_or_changed_cadence(database: Engine) -> None:
    repository = configured(database)
    occurrence = due(policy())
    with pytest.raises(RecurringWorkflowConflictError, match="identity"):
        repository.claim_occurrence(occurrence.model_copy(update={"id": "b" * 64}))
    repository.save_schedule(policy(hour=9), expected_revision=1)
    with pytest.raises(RecurringWorkflowConflictError, match="cadence"):
        repository.claim_occurrence(occurrence)


def test_unknown_claim_and_reservation_survive_database_reopen(database: Engine) -> None:
    repository = configured(database)
    occurrence = due(policy())
    owner = repository.claim_occurrence(occurrence).owner_token
    assert owner is not None
    assert (
        repository.reserve_dispatch(occurrence.id, owner, PROFILE, IDENTITY, NOW, 1)
        is DispatchAdmission.RESERVED
    )
    database.dispose()
    fresh = repo(database)
    assert fresh.claim_occurrence(occurrence).owner_token is None
    assert fresh.claim_occurrence(occurrence).existing_summary is None
    tomorrow = due(policy(), NOW + timedelta(days=1))
    next_owner = fresh.claim_occurrence(tomorrow).owner_token
    assert next_owner is not None
    assert (
        fresh.reserve_dispatch(
            tomorrow.id, next_owner, PROFILE, IDENTITY, NOW + timedelta(days=1), 1
        )
        is DispatchAdmission.DUPLICATE
    )
    assert fresh.list_summaries(PROFILE) == []


class FixtureExecutor:
    execution_kind = "OFFLINE_FIXTURE"

    def __init__(self) -> None:
        self.discovery_count = 0
        self.executions = 0

    def discover(self, profile_id: UUID, limit: int) -> tuple[OfflineFixtureJob, ...]:
        self.discovery_count += 1
        return (
            OfflineFixtureJob(
                profile_id=profile_id,
                workflow_id=UUID(int=80),
                canonical_identity=IDENTITY,
                review=ReviewDecision.APPROVED,
            ),
        )

    def execute(self, _job: OfflineFixtureJob) -> OfflineFixtureResult:
        self.executions += 1
        return OfflineFixtureResult(submission_attempted=True, uncertain=True)


def test_runner_persists_uncertain_summary_and_replays_without_redispatch(database: Engine) -> None:
    repository = configured(database)
    executor = FixtureExecutor()
    result = OfflineRecurringWorkflowRunner(repository).run_due(policy(), NOW, executor)  # type: ignore[arg-type]
    assert result.disposition is RunDisposition.EXECUTED
    assert result.summary is not None and result.summary.status is RunStatus.UNCERTAIN
    database.dispose()
    fresh = repo(database)
    replay = OfflineRecurringWorkflowRunner(fresh).run_due(policy(), NOW, executor)  # type: ignore[arg-type]
    assert replay.disposition is RunDisposition.REPLAY and replay.summary == result.summary
    assert executor.discovery_count == executor.executions == 1
    assert fresh.list_summaries(PROFILE) == [result.summary]
    assert fresh.list_summaries(OTHER) == []


def test_completion_and_read_reject_foreign_summary_scope(database: Engine) -> None:
    repository = configured(database)
    occurrence = due(policy())
    owner = repository.claim_occurrence(occurrence).owner_token
    assert owner is not None
    foreign = due(policy(profile_id=OTHER))
    summary = OfflineRunSummary(occurrence=foreign, observed_at=NOW, status=RunStatus.COMPLETED)
    with pytest.raises(RecurringWorkflowConflictError, match="Completion scope"):
        repository.complete_occurrence(occurrence.id, owner, summary)
    with Session(database) as session:
        row = session.get(RecurringWorkflowOccurrenceRow, occurrence.id)
        assert row is not None
        row.summary_json = summary.model_dump(mode="json")
        session.commit()
    with pytest.raises(RecurringWorkflowConflictError, match="summary scope"):
        repository.list_summaries(PROFILE)
    with pytest.raises(RecurringWorkflowConflictError, match="summary scope"):
        repository.claim_occurrence(occurrence)


@pytest.mark.parametrize(
    "changes",
    [
        {"jobs_discovered": 101},
        {"submission_confirmed": -1},
        {"observed_at": NOW.replace(tzinfo=None)},
    ],
)
def test_summary_payload_rejects_unbounded_or_naive_values(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        OfflineRunSummary.model_validate(
            {"occurrence": due(policy()), "observed_at": NOW, "status": "COMPLETED", **changes}
        )
