import hashlib
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID

import pytest
from pydantic import ValidationError

from job_apply_pro.domain.recurring_workflows import (
    DailyActivityEvent,
    DailyWorkflowSchedule,
    OfflineFixtureJob,
    OfflineFixtureResult,
    OfflineRunSummary,
    PlannedOccurrence,
    ProfileDispatchBudget,
    ReviewDecision,
    RunNextAction,
    RunNoticeReason,
    RunStatus,
    latest_due_occurrence,
    summarize_daily_applications,
)
from job_apply_pro.domain.workflow import VerificationResult, WorkflowState
from job_apply_pro.services.recurring_workflows import (
    DispatchAdmission,
    OccurrenceClaim,
    OfflineRecurringWorkflowRunner,
    RunDisposition,
)

PROFILE = UUID("00000000-0000-4000-8000-000000000001")
OTHER_PROFILE = UUID("00000000-0000-4000-8000-000000000002")
SCHEDULE = UUID("00000000-0000-4000-8000-000000000003")
OTHER_SCHEDULE = UUID("00000000-0000-4000-8000-000000000004")
NOW = datetime(2026, 10, 21, 14, tzinfo=UTC)


def schedule(**changes: object) -> DailyWorkflowSchedule:
    return DailyWorkflowSchedule.model_validate(
        {
            "id": SCHEDULE,
            "profile_id": PROFILE,
            "time_zone": "UTC",
            "hour": 8,
            "enabled": True,
            **changes,
        }
    )


def job(
    number: int,
    *,
    profile_id: UUID = PROFILE,
    review: ReviewDecision = ReviewDecision.APPROVED,
) -> OfflineFixtureJob:
    return OfflineFixtureJob(
        profile_id=profile_id,
        workflow_id=UUID(int=number + 100),
        canonical_identity=hashlib.sha256(f"normalized-job-{number}".encode()).hexdigest(),
        review=review,
    )


class MemoryLedger:
    """Test fixture only; not a durable implementation or production default."""

    def __init__(self, cap: int = 2) -> None:
        self.claim_calls = 0
        self.budget_calls = 0
        self.claims: dict[str, tuple[str, PlannedOccurrence, OfflineRunSummary | None]] = {}
        self.reservations: dict[tuple[UUID, str], tuple[str, datetime]] = {}
        self.budgets = {
            profile: ProfileDispatchBudget(profile_id=profile, max_dispatches_per_utc_day=cap)
            for profile in (PROFILE, OTHER_PROFILE)
        }

    def profile_budget(self, profile_id: UUID) -> ProfileDispatchBudget | None:
        self.budget_calls += 1
        return self.budgets.get(profile_id)

    def claim_occurrence(self, occurrence: PlannedOccurrence) -> OccurrenceClaim:
        self.claim_calls += 1
        if occurrence.id in self.claims:
            return OccurrenceClaim(None, self.claims[occurrence.id][2])
        owner = f"test-owner-{len(self.claims) + 1}"
        self.claims[occurrence.id] = (owner, occurrence, None)
        return OccurrenceClaim(owner)

    def reserve_dispatch(
        self,
        occurrence_id: str,
        owner_token: str,
        profile_id: UUID,
        canonical_identity: str,
        budget_at: datetime,
        budget_revision: int,
    ) -> DispatchAdmission:
        owner, occurrence, _ = self.claims[occurrence_id]
        assert owner_token == owner and profile_id == occurrence.profile_id
        budget = self.budgets.get(profile_id)
        if budget is None or budget.revision != budget_revision:
            return DispatchAdmission.BUDGET_CHANGED
        identity = (profile_id, canonical_identity)
        if identity in self.reservations:
            return DispatchAdmission.DUPLICATE
        already_reserved = sum(
            profile == profile_id and at.astimezone(UTC).date() == budget_at.astimezone(UTC).date()
            for (profile, _), (_, at) in self.reservations.items()
        )
        if already_reserved >= budget.max_dispatches_per_utc_day:
            return DispatchAdmission.DAILY_CAP
        self.reservations[identity] = (occurrence_id, budget_at)
        return DispatchAdmission.RESERVED

    def complete_occurrence(
        self, occurrence_id: str, owner_token: str, summary: OfflineRunSummary
    ) -> bool:
        owner, occurrence, previous = self.claims[occurrence_id]
        if owner_token != owner or previous is not None:
            return False
        self.claims[occurrence_id] = (owner, occurrence, summary)
        return True


class FixtureExecutor:
    execution_kind: Literal["OFFLINE_FIXTURE"] = "OFFLINE_FIXTURE"

    def __init__(
        self,
        jobs: tuple[OfflineFixtureJob, ...],
        results: tuple[OfflineFixtureResult | Exception, ...] = (),
    ) -> None:
        self.jobs = jobs
        self.results = results
        self.discover_calls = 0
        self.executed: list[OfflineFixtureJob] = []
        self.before_execute: object = None

    def discover(self, profile_id: UUID, limit: int) -> Iterable[OfflineFixtureJob]:
        self.discover_calls += 1
        return iter(self.jobs)

    def execute(self, item: OfflineFixtureJob) -> OfflineFixtureResult:
        self.executed.append(item)
        result = self.results[len(self.executed) - 1] if self.results else OfflineFixtureResult()
        if isinstance(result, Exception):
            raise result
        return result


def test_default_disabled_schedule_never_claims_or_discovers() -> None:
    policy = DailyWorkflowSchedule(id=SCHEDULE, profile_id=PROFILE, time_zone="UTC", hour=8)
    ledger = MemoryLedger()
    executor = FixtureExecutor((job(1),))
    decision = OfflineRecurringWorkflowRunner(ledger).run_due(policy, NOW, executor)
    assert decision.disposition is RunDisposition.DISABLED
    assert latest_due_occurrence(policy, NOW) is None
    assert ledger.claim_calls == executor.discover_calls == 0
    assert ledger.budget_calls == 0
    assert not ledger.reservations and not executor.executed


def test_nonfixture_marker_is_rejected_before_any_claim() -> None:
    ledger = MemoryLedger()
    executor = FixtureExecutor(())
    object.__setattr__(executor, "execution_kind", "LIVE")
    with pytest.raises(ValueError, match="offline fixture"):
        OfflineRecurringWorkflowRunner(ledger).run_due(schedule(), NOW, executor)
    assert ledger.claim_calls == executor.discover_calls == 0


def test_negative_summary_context_is_rejected_before_any_claim() -> None:
    ledger = MemoryLedger()
    executor = FixtureExecutor(())
    with pytest.raises(ValueError, match="cannot be negative"):
        OfflineRecurringWorkflowRunner(ledger).run_due(
            schedule(), NOW, executor, recruiter_messages=-1
        )
    assert ledger.claim_calls == executor.discover_calls == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"time_zone": "No/Such_Zone"},
        {"hour": 24},
        {"minute": 60},
        {"weekdays": []},
        {"weekdays": [0, 0]},
        {"weekdays": [7]},
        {"max_catch_up_days": 8},
        {"max_jobs_per_run": 101},
    ],
)
def test_invalid_policy_is_rejected(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        schedule(**changes)


def test_naive_clock_is_rejected() -> None:
    with pytest.raises(ValueError, match="UTC offset"):
        latest_due_occurrence(schedule(), datetime(2026, 10, 21, 14))


def test_future_occurrence_does_not_claim() -> None:
    ledger = MemoryLedger()
    executor = FixtureExecutor(())
    decision = OfflineRecurringWorkflowRunner(ledger).run_due(schedule(hour=15), NOW, executor)
    assert decision.disposition is RunDisposition.NOT_DUE
    assert ledger.claim_calls == executor.discover_calls == 0


def test_authoritative_profile_budget_defaults_to_zero_and_cannot_be_overridden_by_schedule() -> (
    None
):
    assert ProfileDispatchBudget(profile_id=PROFILE).max_dispatches_per_utc_day == 0
    with pytest.raises(ValidationError):
        ProfileDispatchBudget(profile_id=PROFILE, max_dispatches_per_utc_day=-1)
    with pytest.raises(ValidationError):
        ProfileDispatchBudget(profile_id=PROFILE, revision=0)
    with pytest.raises(ValidationError, match="Extra inputs"):
        schedule(max_dispatches_per_utc_day=100)


def test_missing_profile_budget_does_not_claim_or_discover() -> None:
    ledger = MemoryLedger()
    del ledger.budgets[PROFILE]
    executor = FixtureExecutor((job(1),))
    decision = OfflineRecurringWorkflowRunner(ledger).run_due(schedule(), NOW, executor)
    assert decision.disposition is RunDisposition.BUDGET_REQUIRED
    assert ledger.claim_calls == executor.discover_calls == 0


def test_budget_revision_change_before_dispatch_requires_review_without_effect() -> None:
    ledger = MemoryLedger(cap=1)

    class ChangingBudget(FixtureExecutor):
        def discover(self, profile_id: UUID, limit: int) -> Iterable[OfflineFixtureJob]:
            ledger.budgets[PROFILE] = ProfileDispatchBudget(
                profile_id=PROFILE, revision=2, max_dispatches_per_utc_day=100
            )
            return super().discover(profile_id, limit)

    executor = ChangingBudget((job(1),))
    report = OfflineRecurringWorkflowRunner(ledger).run_due(schedule(), NOW, executor).summary
    assert report is not None and report.status is RunStatus.FAILED
    assert report.dispatch_reserved == 0 and report.required_user_actions == 1
    assert not executor.executed and not ledger.reservations
    assert report.notices[0].reason is RunNoticeReason.BUDGET_CHANGED
    assert report.notices[0].next_action is RunNextAction.REVIEW_BUDGET


def test_foreign_profile_budget_is_rejected_before_claim() -> None:
    ledger = MemoryLedger()
    ledger.budgets[PROFILE] = ProfileDispatchBudget(profile_id=OTHER_PROFILE)
    with pytest.raises(ValueError, match="another candidate"):
        OfflineRecurringWorkflowRunner(ledger).run_due(schedule(), NOW, FixtureExecutor(()))
    assert ledger.claim_calls == 0


def test_spring_gap_is_skipped_instead_of_moved_to_another_hour() -> None:
    policy = schedule(time_zone="America/New_York", hour=2, minute=30)
    assert latest_due_occurrence(policy, datetime(2026, 3, 8, 8, tzinfo=UTC)) is None


def test_fall_fold_uses_first_instant_with_one_stable_occurrence_id() -> None:
    policy = schedule(time_zone="America/New_York", hour=1, minute=30)
    first = latest_due_occurrence(policy, datetime(2026, 11, 1, 5, 31, tzinfo=UTC))
    second = latest_due_occurrence(policy, datetime(2026, 11, 1, 6, 31, tzinfo=UTC))
    assert first == second and first is not None
    assert first.scheduled_at == datetime(2026, 11, 1, 5, 30, tzinfo=UTC)


def test_missed_run_uses_latest_only_within_explicit_lookback() -> None:
    friday_only = schedule(weekdays=(4,), max_catch_up_days=2)
    due = latest_due_occurrence(friday_only, datetime(2026, 10, 25, 14, tzinfo=UTC))
    assert due is not None and due.local_date == date(2026, 10, 23)
    assert latest_due_occurrence(friday_only, datetime(2026, 10, 26, 14, tzinfo=UTC)) is None
    today = latest_due_occurrence(schedule(max_catch_up_days=7), NOW)
    assert today is not None and today.local_date == NOW.date()


def test_changing_hour_on_same_local_day_does_not_create_second_occurrence() -> None:
    first = latest_due_occurrence(schedule(hour=8), NOW)
    second = latest_due_occurrence(schedule(hour=9), NOW)
    assert first is not None and second is not None and first.id == second.id


def test_completed_occurrence_replay_never_calls_executor_twice() -> None:
    ledger = MemoryLedger()
    executor = FixtureExecutor((job(1),))
    runner = OfflineRecurringWorkflowRunner(ledger)
    first = runner.run_due(schedule(), NOW, executor)
    second = runner.run_due(schedule(), NOW, executor)
    assert first.disposition is RunDisposition.EXECUTED
    assert second.disposition is RunDisposition.REPLAY and second.summary == first.summary
    assert executor.discover_calls == len(executor.executed) == 1


@pytest.mark.parametrize(
    "changed_scope",
    [
        {"id": "f" * 64},
        {"profile_id": OTHER_PROFILE},
        {"schedule_id": OTHER_SCHEDULE},
        {"local_date": date(2026, 10, 22)},
    ],
)
def test_foreign_or_mismatched_replay_refused_before_new_discovery_or_dispatch(
    changed_scope: dict[str, object],
) -> None:
    ledger = MemoryLedger()
    runner = OfflineRecurringWorkflowRunner(ledger)
    completed = runner.run_due(schedule(), NOW, FixtureExecutor((job(1),))).summary
    assert completed is not None
    occurrence = completed.occurrence
    owner, claimed, _ = ledger.claims[occurrence.id]
    mismatched = completed.model_copy(
        update={"occurrence": occurrence.model_copy(update=changed_scope)}
    )
    ledger.claims[occurrence.id] = (owner, claimed, mismatched)
    retry_executor = FixtureExecutor((job(2),))
    with pytest.raises(ValueError, match="requested occurrence scope") as failure:
        runner.run_due(schedule(), NOW, retry_executor)
    assert str(OTHER_PROFILE) not in str(failure.value)
    assert retry_executor.discover_calls == 0 and not retry_executor.executed
    assert len(ledger.reservations) == 1


def test_original_summary_replays_after_hour_and_zone_change_on_same_local_date() -> None:
    ledger = MemoryLedger()
    runner = OfflineRecurringWorkflowRunner(ledger)
    completed = runner.run_due(schedule(), NOW, FixtureExecutor((job(1),))).summary
    retry_executor = FixtureExecutor((job(2),))
    decision = runner.run_due(schedule(hour=10, time_zone="Europe/London"), NOW, retry_executor)
    assert completed is not None and decision.disposition is RunDisposition.REPLAY
    assert decision.summary is not None and decision.summary == completed
    assert decision.summary.occurrence.scheduled_at == NOW.replace(hour=8)
    assert retry_executor.discover_calls == 0 and not retry_executor.executed


def test_claim_survives_a_missing_completion_without_redispatch() -> None:
    ledger = MemoryLedger()
    due = latest_due_occurrence(schedule(), NOW)
    assert due is not None
    ledger.claim_occurrence(due)
    executor = FixtureExecutor((job(1),))
    result = OfflineRecurringWorkflowRunner(ledger).run_due(schedule(), NOW, executor)
    assert result.disposition is RunDisposition.ALREADY_CLAIMED_OR_UNCERTAIN
    assert executor.discover_calls == 0 and not executor.executed


def test_claim_and_job_reservation_happen_before_fixture_dispatch() -> None:
    ledger = MemoryLedger()

    class InspectingExecutor(FixtureExecutor):
        def execute(self, item: OfflineFixtureJob) -> OfflineFixtureResult:
            assert ledger.claims
            assert (PROFILE, item.canonical_identity) in ledger.reservations
            return super().execute(item)

    result = OfflineRecurringWorkflowRunner(ledger).run_due(
        schedule(), NOW, InspectingExecutor((job(1),))
    )
    assert result.summary is not None and result.summary.dispatch_reserved == 1


def test_review_required_and_rejected_jobs_never_reserve_or_execute() -> None:
    ledger = MemoryLedger()
    executor = FixtureExecutor(
        (job(1, review=ReviewDecision.REQUIRED), job(2, review=ReviewDecision.REJECTED))
    )
    report = OfflineRecurringWorkflowRunner(ledger).run_due(schedule(), NOW, executor).summary
    assert report is not None and report.review_required == report.skipped == 1
    assert report.required_user_actions == 1 and not ledger.reservations
    assert not executor.executed


def test_daily_cap_counts_all_reservations_not_only_confirmations() -> None:
    ledger = MemoryLedger()
    executor = FixtureExecutor((job(1), job(2), job(3)))
    report = OfflineRecurringWorkflowRunner(ledger).run_due(schedule(), NOW, executor).summary
    assert report is not None and report.dispatch_reserved == 2 and report.cap_deferred == 1
    assert report.submission_confirmed == 0 and len(executor.executed) == 2


def test_zero_dispatch_cap_permits_discovery_but_no_dispatch() -> None:
    ledger = MemoryLedger(cap=0)
    executor = FixtureExecutor((job(1),))
    report = OfflineRecurringWorkflowRunner(ledger).run_due(schedule(), NOW, executor).summary
    assert report is not None and report.cap_deferred == 1
    assert not executor.executed and not ledger.reservations


def test_duplicate_identity_suppressed_within_and_across_schedules_and_days() -> None:
    ledger = MemoryLedger()
    runner = OfflineRecurringWorkflowRunner(ledger)
    first = runner.run_due(schedule(), NOW, FixtureExecutor((job(1), job(1)))).summary
    same_day = runner.run_due(schedule(id=OTHER_SCHEDULE), NOW, FixtureExecutor((job(1),))).summary
    next_day_executor = FixtureExecutor((job(1),))
    next_day = runner.run_due(schedule(), NOW + timedelta(days=1), next_day_executor).summary
    assert first is not None and first.dispatch_reserved == 1 and first.duplicates == 1
    assert same_day is not None and same_day.dispatch_reserved == 0 and same_day.duplicates == 1
    assert next_day is not None and next_day.duplicates == 1 and not next_day_executor.executed


def test_other_profile_can_process_same_canonical_job_identity() -> None:
    ledger = MemoryLedger()
    runner = OfflineRecurringWorkflowRunner(ledger)
    runner.run_due(schedule(), NOW, FixtureExecutor((job(1),)))
    executor = FixtureExecutor((job(1, profile_id=OTHER_PROFILE),))
    report = runner.run_due(schedule(profile_id=OTHER_PROFILE), NOW, executor).summary
    assert report is not None and report.dispatch_reserved == 1


def test_cross_zone_schedules_share_one_profile_utc_budget() -> None:
    ledger = MemoryLedger(cap=1)
    runner = OfflineRecurringWorkflowRunner(ledger)
    runner.run_due(schedule(), NOW, FixtureExecutor((job(1),)))
    executor = FixtureExecutor((job(2),))
    report = runner.run_due(
        schedule(
            id=OTHER_SCHEDULE,
            time_zone="America/Los_Angeles",
            hour=1,
        ),
        NOW,
        executor,
    ).summary
    assert report is not None and report.cap_deferred == 1 and not executor.executed


def test_unknown_outcome_retains_reservation_consumes_cap_and_stops_batch() -> None:
    ledger = MemoryLedger(cap=1)
    runner = OfflineRecurringWorkflowRunner(ledger)
    executor = FixtureExecutor((job(1), job(2)), (RuntimeError("synthetic interruption"),))
    first = runner.run_due(schedule(), NOW, executor).summary
    assert first is not None and first.status is RunStatus.UNCERTAIN
    assert first.unknown_dispatches == first.dispatch_reserved == first.required_user_actions == 1
    assert first.submission_attempted == first.submission_confirmed == 0
    assert first.notices[0].workflow_id == job(1).workflow_id
    assert first.notices[0].next_action is RunNextAction.RECONCILE_DISPATCH
    assert len(executor.executed) == 1
    blocked = runner.run_due(
        schedule(id=OTHER_SCHEDULE),
        NOW,
        FixtureExecutor((job(1), job(2))),
    ).summary
    assert blocked is not None and blocked.duplicates == blocked.cap_deferred == 1
    retry_executor = FixtureExecutor((job(1),))
    tomorrow = runner.run_due(schedule(), NOW + timedelta(days=1), retry_executor).summary
    assert tomorrow is not None and tomorrow.duplicates == 1 and not retry_executor.executed


def test_run_notices_preserve_per_job_reasons_and_next_actions() -> None:
    ledger = MemoryLedger(cap=1)
    executor = FixtureExecutor(
        (
            job(1, review=ReviewDecision.REQUIRED),
            job(2, review=ReviewDecision.REJECTED),
            job(3),
            job(3),
            job(4),
        )
    )
    report = OfflineRecurringWorkflowRunner(ledger).run_due(schedule(), NOW, executor).summary
    assert report is not None
    assert [(item.workflow_id, item.reason, item.next_action) for item in report.notices] == [
        (job(1).workflow_id, RunNoticeReason.REVIEW_REQUIRED, RunNextAction.REVIEW_JOB),
        (job(2).workflow_id, RunNoticeReason.REJECTED, RunNextAction.NONE),
        (job(3).workflow_id, RunNoticeReason.DUPLICATE, RunNextAction.NONE),
        (job(4).workflow_id, RunNoticeReason.DAILY_CAP, RunNextAction.WAIT_FOR_BUDGET),
    ]


def test_confirmation_requires_explicit_passed_verification() -> None:
    for values in (
        {"submission_confirmed": True},
        {"submission_attempted": True, "submission_confirmed": True},
        {
            "submission_attempted": True,
            "submission_confirmed": True,
            "verification": "FAILED",
        },
        {
            "submission_attempted": True,
            "submission_confirmed": True,
            "verification": "PASSED",
            "uncertain": True,
        },
    ):
        with pytest.raises(ValidationError):
            OfflineFixtureResult.model_validate(values)


def test_invalid_executor_confirmation_is_unknown_and_never_counted_confirmed() -> None:
    invalid = OfflineFixtureResult.model_construct(
        submission_attempted=True, submission_confirmed=True
    )
    ledger = MemoryLedger()
    executor = FixtureExecutor((job(1),), (invalid,))
    report = OfflineRecurringWorkflowRunner(ledger).run_due(schedule(), NOW, executor).summary
    assert report is not None and report.status is RunStatus.UNCERTAIN
    assert report.dispatch_reserved == report.unknown_dispatches == 1
    assert report.submission_confirmed == report.submission_attempted == 0
    assert len(ledger.reservations) == 1


def test_discovery_failure_is_recorded_and_same_occurrence_not_retried() -> None:
    class BrokenDiscovery(FixtureExecutor):
        def discover(self, profile_id: UUID, limit: int) -> Iterable[OfflineFixtureJob]:
            self.discover_calls += 1
            raise RuntimeError("synthetic source failure")

    ledger = MemoryLedger()
    executor = BrokenDiscovery(())
    runner = OfflineRecurringWorkflowRunner(ledger)
    first = runner.run_due(schedule(), NOW, executor)
    second = runner.run_due(schedule(), NOW, executor)
    assert first.summary is not None and first.summary.status is RunStatus.FAILED
    assert first.summary.errors == 1 and first.summary.dispatch_reserved == 0
    assert second.disposition is RunDisposition.REPLAY and executor.discover_calls == 1


def test_completion_ownership_failure_does_not_permit_redispatch() -> None:
    class LostOwnership(MemoryLedger):
        def complete_occurrence(
            self, occurrence_id: str, owner_token: str, summary: OfflineRunSummary
        ) -> bool:
            return False

    ledger = LostOwnership()
    executor = FixtureExecutor((job(1),))
    runner = OfflineRecurringWorkflowRunner(ledger)
    with pytest.raises(RuntimeError, match="ownership is uncertain"):
        runner.run_due(schedule(), NOW, executor)
    retry = runner.run_due(schedule(), NOW, executor)
    assert retry.disposition is RunDisposition.ALREADY_CLAIMED_OR_UNCERTAIN
    assert len(executor.executed) == 1


def test_run_summary_keeps_attempted_unconfirmed_and_verified_counts_separate() -> None:
    executor = FixtureExecutor(
        (job(1), job(2)),
        (
            OfflineFixtureResult(submission_attempted=True),
            OfflineFixtureResult(
                submission_attempted=True,
                submission_confirmed=True,
                verification=VerificationResult.PASSED,
            ),
        ),
    )
    report = (
        OfflineRecurringWorkflowRunner(MemoryLedger())
        .run_due(schedule(), NOW, executor, recruiter_messages=2, upcoming_interviews=1)
        .summary
    )
    assert report is not None
    assert report.submission_attempted == 2
    assert report.submission_confirmed == report.unconfirmed_submissions == 1
    assert report.recruiter_messages == 2 and report.upcoming_interviews == 1


def test_pending_captcha_assessment_and_uncertainty_count_one_user_action() -> None:
    executor = FixtureExecutor(
        (job(1),),
        (OfflineFixtureResult(pending_captcha=True, pending_assessment=True, uncertain=True),),
    )
    report = (
        OfflineRecurringWorkflowRunner(MemoryLedger()).run_due(schedule(), NOW, executor).summary
    )
    assert report is not None and report.status is RunStatus.UNCERTAIN
    assert (
        report.pending_captchas == report.pending_assessments == report.required_user_actions == 1
    )


def test_other_candidate_fixture_is_rejected_before_reservation_or_dispatch() -> None:
    ledger = MemoryLedger()
    executor = FixtureExecutor((job(1, profile_id=OTHER_PROFILE),))
    report = OfflineRecurringWorkflowRunner(ledger).run_due(schedule(), NOW, executor).summary
    assert report is not None and report.status is RunStatus.FAILED and report.errors == 1
    assert not ledger.reservations and not executor.executed


def test_discovery_batch_is_bounded_even_if_executor_ignores_limit() -> None:
    executor = FixtureExecutor(tuple(job(index) for index in range(8)))
    report = (
        OfflineRecurringWorkflowRunner(MemoryLedger())
        .run_due(schedule(max_jobs_per_run=2), NOW, executor)
        .summary
    )
    assert report is not None and report.discovery_truncated
    assert report.jobs_discovered == len(executor.executed) == 2


def test_daily_event_summary_filters_profile_and_half_open_local_day_and_verification() -> None:
    workflow = job(1).workflow_id
    midnight = datetime(2026, 10, 21, 4, tzinfo=UTC)
    events = (
        DailyActivityEvent(
            profile_id=PROFILE,
            workflow_id=workflow,
            next_state=WorkflowState.SUBMISSION_ATTEMPTED,
            occurred_at=midnight,
        ),
        DailyActivityEvent(
            profile_id=PROFILE,
            workflow_id=workflow,
            next_state=WorkflowState.SUBMISSION_ATTEMPTED,
            occurred_at=midnight + timedelta(hours=1),
        ),
        DailyActivityEvent(
            profile_id=PROFILE,
            workflow_id=workflow,
            next_state=WorkflowState.SUBMISSION_CONFIRMED,
            verification=VerificationResult.FAILED,
            occurred_at=midnight + timedelta(hours=2),
        ),
        DailyActivityEvent(
            profile_id=OTHER_PROFILE,
            workflow_id=job(2).workflow_id,
            next_state=WorkflowState.SUBMISSION_ATTEMPTED,
            occurred_at=midnight,
        ),
        DailyActivityEvent(
            profile_id=PROFILE,
            workflow_id=job(3).workflow_id,
            next_state=WorkflowState.SUBMISSION_ATTEMPTED,
            occurred_at=midnight + timedelta(days=1),
        ),
    )
    summary = summarize_daily_applications(PROFILE, date(2026, 10, 21), "America/New_York", events)
    assert summary.window_start == midnight
    assert summary.window_end == midnight + timedelta(days=1)
    assert summary.submission_attempted == 1 and summary.submission_confirmed == 0


def test_daily_confirmation_may_follow_prior_day_attempt_and_dst_day_is_not_24_hours() -> None:
    workflow = job(1).workflow_id
    events = (
        DailyActivityEvent(
            profile_id=PROFILE,
            workflow_id=workflow,
            next_state=WorkflowState.SUBMISSION_ATTEMPTED,
            occurred_at=datetime(2026, 3, 8, 4, 59, tzinfo=UTC),
        ),
        DailyActivityEvent(
            profile_id=PROFILE,
            workflow_id=workflow,
            next_state=WorkflowState.SUBMISSION_CONFIRMED,
            verification=VerificationResult.PASSED,
            occurred_at=datetime(2026, 3, 8, 7, tzinfo=UTC),
        ),
    )
    summary = summarize_daily_applications(PROFILE, date(2026, 3, 8), "America/New_York", events)
    assert summary.window_end - summary.window_start == timedelta(hours=23)
    assert summary.submission_attempted == 0 and summary.submission_confirmed == 1


def test_daily_events_require_aware_timestamp() -> None:
    with pytest.raises(ValidationError, match="UTC offset"):
        DailyActivityEvent(
            profile_id=PROFILE,
            workflow_id=job(1).workflow_id,
            next_state=WorkflowState.SUBMISSION_ATTEMPTED,
            occurred_at=datetime(2026, 10, 21),
        )
