"""Explicitly offline fixture execution for the recurring-workflow core.

No timer, API route, OS task, provider client or production executor is wired.
The executor marker is an internal dependency-injection contract, not a network
or security sandbox for arbitrary Python implementations.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from itertools import islice
from typing import Literal, Protocol
from uuid import UUID

from job_apply_pro.domain.recurring_workflows import (
    DailyWorkflowSchedule,
    OfflineFixtureJob,
    OfflineFixtureResult,
    OfflineRunSummary,
    PlannedOccurrence,
    ProfileDispatchBudget,
    ReviewDecision,
    RunJobNotice,
    RunNextAction,
    RunNoticeReason,
    RunStatus,
    latest_due_occurrence,
    require_aware,
)


class DispatchAdmission(StrEnum):
    RESERVED = "RESERVED"
    DUPLICATE = "DUPLICATE"
    DAILY_CAP = "DAILY_CAP"
    BUDGET_CHANGED = "BUDGET_CHANGED"


@dataclass(frozen=True)
class OccurrenceClaim:
    owner_token: str | None
    existing_summary: OfflineRunSummary | None = None


class OfflineFixtureExecutor(Protocol):
    execution_kind: Literal["OFFLINE_FIXTURE"]

    def discover(self, profile_id: UUID, limit: int) -> Iterable[OfflineFixtureJob]: ...

    def execute(self, job: OfflineFixtureJob) -> OfflineFixtureResult: ...


class RunLedger(Protocol):
    """Persistence seam; callers must supply transactional ownership semantics.

    Production integration must durably commit occurrence ownership before any
    dispatch, atomically reserve (profile, canonical identity) across ALL days
    and schedules, and consume the profile/UTC-day cap for every reservation.
    The ledger owns one authoritative budget per profile; reserve_dispatch must
    compare its current revision to the coordinator's snapshot before reserving.
    Existing or uncertain reservations are never automatically released. The
    owner token fences stale completion. There is no in-memory production store.
    """

    def profile_budget(self, profile_id: UUID) -> ProfileDispatchBudget | None: ...

    def claim_occurrence(self, occurrence: PlannedOccurrence) -> OccurrenceClaim: ...

    def reserve_dispatch(
        self,
        occurrence_id: str,
        owner_token: str,
        profile_id: UUID,
        canonical_identity: str,
        budget_at: datetime,
        budget_revision: int,
    ) -> DispatchAdmission: ...

    def complete_occurrence(
        self, occurrence_id: str, owner_token: str, summary: OfflineRunSummary
    ) -> bool: ...


class RunDisposition(StrEnum):
    DISABLED = "DISABLED"
    NOT_DUE = "NOT_DUE"
    BUDGET_REQUIRED = "BUDGET_REQUIRED"
    ALREADY_CLAIMED_OR_UNCERTAIN = "ALREADY_CLAIMED_OR_UNCERTAIN"
    REPLAY = "REPLAY"
    EXECUTED = "EXECUTED"


@dataclass(frozen=True)
class RunDecision:
    disposition: RunDisposition
    summary: OfflineRunSummary | None = None


class OfflineRecurringWorkflowRunner:
    def __init__(self, ledger: RunLedger) -> None:
        self._ledger = ledger

    def run_due(
        self,
        schedule: DailyWorkflowSchedule,
        now: datetime,
        executor: OfflineFixtureExecutor,
        *,
        recruiter_messages: int = 0,
        upcoming_interviews: int = 0,
    ) -> RunDecision:
        now = require_aware(now)
        if not schedule.enabled:
            return RunDecision(RunDisposition.DISABLED)
        occurrence = latest_due_occurrence(schedule, now)
        if occurrence is None:
            return RunDecision(RunDisposition.NOT_DUE)
        if executor.execution_kind != "OFFLINE_FIXTURE":
            raise ValueError("Only an explicitly offline fixture executor is supported")
        if not 0 <= recruiter_messages <= 1_000_000 or not 0 <= upcoming_interviews <= 1_000_000:
            raise ValueError("Summary context counts cannot be negative or exceed supported bounds")
        budget = self._ledger.profile_budget(schedule.profile_id)
        if budget is None:
            return RunDecision(RunDisposition.BUDGET_REQUIRED)
        if budget.profile_id != schedule.profile_id:
            raise ValueError("Repository budget belongs to another candidate")
        claim = self._ledger.claim_occurrence(occurrence)
        if claim.owner_token is None:
            if claim.existing_summary is not None:
                stored = claim.existing_summary.occurrence
                if (
                    stored.id != occurrence.id
                    or stored.profile_id != occurrence.profile_id
                    or stored.schedule_id != occurrence.schedule_id
                    or stored.local_date != occurrence.local_date
                ):
                    raise ValueError("Stored replay does not match the requested occurrence scope")
                return RunDecision(RunDisposition.REPLAY, claim.existing_summary)
            return RunDecision(RunDisposition.ALREADY_CLAIMED_OR_UNCERTAIN)

        counts = {
            "jobs_discovered": 0,
            "duplicates": 0,
            "skipped": 0,
            "review_required": 0,
            "cap_deferred": 0,
            "dispatch_reserved": 0,
            "submission_attempted": 0,
            "submission_confirmed": 0,
            "unconfirmed_submissions": 0,
            "unknown_dispatches": 0,
            "errors": 0,
            "pending_captchas": 0,
            "pending_assessments": 0,
            "required_user_actions": 0,
        }
        truncated = False
        status = RunStatus.COMPLETED
        notices: list[RunJobNotice] = []

        def notice(
            item: OfflineFixtureJob | None, reason: RunNoticeReason, action: RunNextAction
        ) -> None:
            notices.append(
                RunJobNotice(
                    workflow_id=item.workflow_id if item is not None else None,
                    reason=reason,
                    next_action=action,
                )
            )

        try:
            jobs = list(
                islice(
                    executor.discover(schedule.profile_id, schedule.max_jobs_per_run),
                    schedule.max_jobs_per_run + 1,
                )
            )
            truncated = len(jobs) > schedule.max_jobs_per_run
            for job in jobs[: schedule.max_jobs_per_run]:
                counts["jobs_discovered"] += 1
                if job.profile_id != schedule.profile_id:
                    counts["errors"] += 1
                    counts["required_user_actions"] += 1
                    notice(
                        None, RunNoticeReason.PROFILE_MISMATCH, RunNextAction.CHECK_PROFILE_SCOPE
                    )
                    status = RunStatus.FAILED
                    break
                if job.review is ReviewDecision.REJECTED:
                    counts["skipped"] += 1
                    notice(job, RunNoticeReason.REJECTED, RunNextAction.NONE)
                    continue
                if job.review is not ReviewDecision.APPROVED:
                    counts["review_required"] += 1
                    counts["required_user_actions"] += 1
                    notice(job, RunNoticeReason.REVIEW_REQUIRED, RunNextAction.REVIEW_JOB)
                    continue
                admission = self._ledger.reserve_dispatch(
                    occurrence.id,
                    claim.owner_token,
                    schedule.profile_id,
                    job.canonical_identity,
                    now,
                    budget.revision,
                )
                if admission is DispatchAdmission.DUPLICATE:
                    counts["duplicates"] += 1
                    notice(job, RunNoticeReason.DUPLICATE, RunNextAction.NONE)
                    continue
                if admission is DispatchAdmission.DAILY_CAP:
                    counts["cap_deferred"] += 1
                    notice(job, RunNoticeReason.DAILY_CAP, RunNextAction.WAIT_FOR_BUDGET)
                    continue
                if admission is DispatchAdmission.BUDGET_CHANGED:
                    counts["required_user_actions"] += 1
                    notice(job, RunNoticeReason.BUDGET_CHANGED, RunNextAction.REVIEW_BUDGET)
                    status = RunStatus.FAILED
                    break
                if admission is not DispatchAdmission.RESERVED:
                    raise ValueError("Ledger returned an invalid dispatch admission")
                counts["dispatch_reserved"] += 1
                try:
                    result = OfflineFixtureResult.model_validate(executor.execute(job))
                except Exception:
                    # We cannot know whether an interrupted executor performed
                    # its effect. Keep its reservation and stop this occurrence.
                    counts["unknown_dispatches"] += 1
                    counts["required_user_actions"] += 1
                    counts["errors"] += 1
                    notice(job, RunNoticeReason.UNKNOWN_DISPATCH, RunNextAction.RECONCILE_DISPATCH)
                    status = RunStatus.UNCERTAIN
                    break
                counts["submission_attempted"] += int(result.submission_attempted)
                counts["submission_confirmed"] += int(result.submission_confirmed)
                counts["unconfirmed_submissions"] += int(
                    result.submission_attempted and not result.submission_confirmed
                )
                counts["errors"] += int(result.error)
                counts["pending_captchas"] += int(result.pending_captcha)
                counts["pending_assessments"] += int(result.pending_assessment)
                counts["required_user_actions"] += int(
                    result.user_action_required
                    or result.pending_captcha
                    or result.pending_assessment
                    or result.uncertain
                    or result.error
                )
                if result.uncertain:
                    counts["unknown_dispatches"] += 1
                    notice(job, RunNoticeReason.UNKNOWN_DISPATCH, RunNextAction.RECONCILE_DISPATCH)
                    status = RunStatus.UNCERTAIN
                    break
                if result.error:
                    status = RunStatus.FAILED
                    notice(job, RunNoticeReason.EXECUTION_ERROR, RunNextAction.INSPECT_FAILURE)
                elif (
                    result.user_action_required
                    or result.pending_captcha
                    or result.pending_assessment
                ):
                    notice(
                        job,
                        RunNoticeReason.INTERVENTION_REQUIRED,
                        RunNextAction.REVIEW_INTERVENTION,
                    )
        except Exception:
            counts["errors"] += 1
            counts["required_user_actions"] += 1
            status = RunStatus.FAILED
            notice(None, RunNoticeReason.DISCOVERY_OR_LEDGER_ERROR, RunNextAction.INSPECT_FAILURE)
        summary = OfflineRunSummary.model_validate(
            {
                "occurrence": occurrence,
                "observed_at": now,
                "status": status,
                "discovery_truncated": truncated,
                "recruiter_messages": recruiter_messages,
                "upcoming_interviews": upcoming_interviews,
                "notices": tuple(notices),
                **counts,
            }
        )
        if not self._ledger.complete_occurrence(occurrence.id, claim.owner_token, summary):
            raise RuntimeError("Occurrence completion ownership is uncertain; do not redispatch")
        return RunDecision(RunDisposition.EXECUTED, summary)
