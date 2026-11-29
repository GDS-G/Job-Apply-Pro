"""Offline recurring-workflow policy and deterministic run reporting.

This module does not register a timer, access a provider, or enable automation.
Daily cadence uses an IANA zone. Dispatch budgets use an explicitly named UTC
day so schedules in different zones cannot reset one profile's daily budget.
"""

import hashlib
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from job_apply_pro.domain.search_policy import SearchPolicyReference
from job_apply_pro.domain.workflow import VerificationResult, WorkflowState


def require_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("A UTC offset is required")
    return value.astimezone(UTC)


class DailyWorkflowSchedule(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID
    profile_id: UUID
    enabled: bool = False
    time_zone: str
    hour: int = Field(ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)
    weekdays: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    max_catch_up_days: int = Field(default=0, ge=0, le=7)
    max_jobs_per_run: int = Field(default=20, ge=1, le=100)
    search_policies: tuple[SearchPolicyReference, ...] = Field(default=(), max_length=20)

    @field_validator("time_zone")
    @classmethod
    def valid_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("A valid IANA time zone is required") from exc
        return value

    @field_validator("weekdays")
    @classmethod
    def valid_weekdays(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if not value or len(value) != len(set(value)) or any(day not in range(7) for day in value):
            raise ValueError("Weekdays must be unique values from 0 through 6")
        return tuple(sorted(value))


class ProfileDispatchBudget(BaseModel):
    """Authoritative repository policy, shared by every schedule for a profile."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    profile_id: UUID
    revision: int = Field(default=1, ge=1)
    max_dispatches_per_utc_day: int = Field(default=0, ge=0, le=100)


class PlannedOccurrence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", revalidate_instances="always")

    id: str = Field(pattern=r"^[a-f0-9]{64}$")
    schedule_id: UUID
    profile_id: UUID
    local_date: date
    time_zone: str = Field(max_length=128)
    scheduled_at: datetime

    _aware = field_validator("scheduled_at")(require_aware)


def latest_due_occurrence(
    schedule: DailyWorkflowSchedule, now: datetime
) -> PlannedOccurrence | None:
    """Return at most one due occurrence, without acquiring or executing it.

    Nonexistent spring-forward wall times are skipped. An ambiguous fall-back
    time uses its first instant. Missed days never form a replay backlog: only
    the latest eligible occurrence within the explicit lookback is considered.
    """
    now = require_aware(now)
    if not schedule.enabled:
        return None
    zone = ZoneInfo(schedule.time_zone)
    today = now.astimezone(zone).date()
    for days_back in range(schedule.max_catch_up_days + 1):
        local_date = today - timedelta(days=days_back)
        if local_date.weekday() not in schedule.weekdays:
            continue
        wall_time = datetime.combine(local_date, time(schedule.hour, schedule.minute))
        instants = {
            candidate
            for fold in (0, 1)
            if (candidate := wall_time.replace(tzinfo=zone, fold=fold).astimezone(UTC))
            .astimezone(zone)
            .replace(tzinfo=None)
            == wall_time
        }
        if not instants:
            continue
        scheduled_at = min(instants)
        if scheduled_at > now:
            continue
        identity = f"{schedule.id}:{schedule.profile_id}:{local_date.isoformat()}"
        return PlannedOccurrence(
            id=hashlib.sha256(identity.encode("ascii")).hexdigest(),
            schedule_id=schedule.id,
            profile_id=schedule.profile_id,
            local_date=local_date,
            time_zone=schedule.time_zone,
            scheduled_at=scheduled_at,
        )
    return None


class ReviewDecision(StrEnum):
    REQUIRED = "REQUIRED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class OfflineFixtureJob(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    profile_id: UUID
    workflow_id: UUID
    canonical_identity: str = Field(pattern=r"^[a-f0-9]{64}$")
    review: ReviewDecision = ReviewDecision.REQUIRED


class OfflineFixtureResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", revalidate_instances="always")

    submission_attempted: bool = False
    submission_confirmed: bool = False
    verification: VerificationResult = VerificationResult.NOT_REQUIRED
    uncertain: bool = False
    error: bool = False
    pending_captcha: bool = False
    pending_assessment: bool = False
    user_action_required: bool = False

    @model_validator(mode="after")
    def verified_confirmation(self) -> "OfflineFixtureResult":
        if self.submission_confirmed and (
            not self.submission_attempted
            or self.verification is not VerificationResult.PASSED
            or self.uncertain
            or self.error
        ):
            raise ValueError("Confirmation requires an observed attempt and passed verification")
        return self


class RunStatus(StrEnum):
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    UNCERTAIN = "UNCERTAIN"


class RunNoticeReason(StrEnum):
    REJECTED = "REJECTED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    DUPLICATE = "DUPLICATE"
    DAILY_CAP = "DAILY_CAP"
    BUDGET_CHANGED = "BUDGET_CHANGED"
    PROFILE_MISMATCH = "PROFILE_MISMATCH"
    UNKNOWN_DISPATCH = "UNKNOWN_DISPATCH"
    EXECUTION_ERROR = "EXECUTION_ERROR"
    INTERVENTION_REQUIRED = "INTERVENTION_REQUIRED"
    DISCOVERY_OR_LEDGER_ERROR = "DISCOVERY_OR_LEDGER_ERROR"


class RunNextAction(StrEnum):
    NONE = "NONE"
    REVIEW_JOB = "REVIEW_JOB"
    WAIT_FOR_BUDGET = "WAIT_FOR_BUDGET"
    REVIEW_BUDGET = "REVIEW_BUDGET"
    CHECK_PROFILE_SCOPE = "CHECK_PROFILE_SCOPE"
    RECONCILE_DISPATCH = "RECONCILE_DISPATCH"
    INSPECT_FAILURE = "INSPECT_FAILURE"
    REVIEW_INTERVENTION = "REVIEW_INTERVENTION"


class RunJobNotice(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", revalidate_instances="always")

    workflow_id: UUID | None
    reason: RunNoticeReason
    next_action: RunNextAction


class OfflineRunSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", revalidate_instances="always")

    occurrence: PlannedOccurrence
    observed_at: datetime
    status: RunStatus
    jobs_discovered: int = Field(default=0, ge=0, le=100)
    discovery_truncated: bool = False
    duplicates: int = Field(default=0, ge=0, le=100)
    skipped: int = Field(default=0, ge=0, le=100)
    review_required: int = Field(default=0, ge=0, le=100)
    cap_deferred: int = Field(default=0, ge=0, le=100)
    dispatch_reserved: int = Field(default=0, ge=0, le=100)
    submission_attempted: int = Field(default=0, ge=0, le=100)
    submission_confirmed: int = Field(default=0, ge=0, le=100)
    unconfirmed_submissions: int = Field(default=0, ge=0, le=100)
    unknown_dispatches: int = Field(default=0, ge=0, le=100)
    errors: int = Field(default=0, ge=0, le=101)
    pending_captchas: int = Field(default=0, ge=0, le=100)
    pending_assessments: int = Field(default=0, ge=0, le=100)
    required_user_actions: int = Field(default=0, ge=0, le=101)
    recruiter_messages: int = Field(default=0, ge=0, le=1_000_000)
    upcoming_interviews: int = Field(default=0, ge=0, le=1_000_000)
    notices: tuple[RunJobNotice, ...] = Field(default=(), max_length=101)

    _aware = field_validator("observed_at")(require_aware)


class DailyActivityEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile_id: UUID
    workflow_id: UUID
    next_state: WorkflowState
    verification: VerificationResult = VerificationResult.NOT_REQUIRED
    occurred_at: datetime

    _aware = field_validator("occurred_at")(require_aware)


class DailyApplicationSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile_id: UUID
    local_date: date
    time_zone: str
    window_start: datetime
    window_end: datetime
    submission_attempted: int
    submission_confirmed: int
    submission_uncertain: int


def summarize_daily_applications(
    profile_id: UUID,
    local_date: date,
    time_zone: str,
    events: tuple[DailyActivityEvent, ...],
) -> DailyApplicationSummary:
    """Count unique workflow evidence in [local midnight, next local midnight).

    Confirmation can occur a day after an attempt, so these are independent
    event-window counts, not a conversion of every attempted job to confirmed.
    """
    zone = ZoneInfo(time_zone)
    start = datetime.combine(local_date, time(), zone).astimezone(UTC)
    end = datetime.combine(local_date + timedelta(days=1), time(), zone).astimezone(UTC)
    selected = tuple(
        event
        for event in events
        if event.profile_id == profile_id and start <= event.occurred_at < end
    )
    attempted = {
        event.workflow_id
        for event in selected
        if event.next_state is WorkflowState.SUBMISSION_ATTEMPTED
    }
    confirmed = {
        event.workflow_id
        for event in selected
        if event.next_state is WorkflowState.SUBMISSION_CONFIRMED
        and event.verification is VerificationResult.PASSED
    }
    uncertain = {
        event.workflow_id
        for event in selected
        if event.next_state is WorkflowState.SUBMISSION_UNCERTAIN
    }
    return DailyApplicationSummary(
        profile_id=profile_id,
        local_date=local_date,
        time_zone=time_zone,
        window_start=start,
        window_end=end,
        submission_attempted=len(attempted),
        submission_confirmed=len(confirmed),
        submission_uncertain=len(uncertain),
    )
