"""One native-reviewed, schedule-bound invocation of existing application authority."""

from datetime import datetime, time, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator, model_validator

from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorization,
    AuthorityModel,
    authority_fingerprint,
)
from job_apply_pro.domain.recurring_configuration import ScheduleConfiguration
from job_apply_pro.domain.recurring_workflows import (
    DailyWorkflowSchedule,
    PlannedOccurrence,
    ProfileDispatchBudget,
    latest_due_occurrence,
    require_aware,
)
from job_apply_pro.services.application_coordinator import ApplicationRunReport


def next_application_occurrence(
    schedule: DailyWorkflowSchedule, now: datetime
) -> PlannedOccurrence:
    """Prefer the latest explicitly catch-up-eligible run, else the next real wall time."""
    now = require_aware(now)
    if not schedule.enabled:
        raise ValueError("An enabled schedule is required")
    due = latest_due_occurrence(schedule, now)
    if due is not None:
        return due
    # At most eight days, including a skipped DST day and a weekly schedule.
    zone = ZoneInfo(schedule.time_zone)
    today = now.astimezone(zone).date()
    for offset in range(9):
        end = datetime.combine(today + timedelta(days=offset + 1), time(), zone)
        candidate = latest_due_occurrence(schedule, end - timedelta(microseconds=1))
        if candidate is not None and candidate.scheduled_at > now:
            return candidate
    raise ValueError("No due occurrence is available inside the authority horizon")


class ScheduledApplicationPreviewRequest(AuthorityModel):
    schedule_id: UUID
    authorization_id: str = Field(min_length=1, max_length=100)
    expected_authorization_revision: int = Field(ge=1)


class ScheduledApplicationPreview(AuthorityModel):
    profile_id: UUID
    application_id: str = Field(min_length=1, max_length=100)
    schedule: ScheduleConfiguration
    budget: ProfileDispatchBudget
    occurrence: PlannedOccurrence
    authorization: ApplicationAuthorization
    canonical_identity: str = Field(pattern=r"^[a-f0-9]{64}$")
    steps_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    runtime_epoch: str = Field(min_length=1, max_length=100)
    requires_open_app: Literal[True] = True
    starts_once: Literal[True] = True
    final_submission_supported: Literal[False] = False

    @model_validator(mode="after")
    def same_scope(self) -> "ScheduledApplicationPreview":
        context = self.authorization.context
        if (
            str(self.profile_id) != context.profile_id
            or self.application_id != context.application_id
            or self.schedule.policy.profile_id != self.profile_id
            or self.budget.profile_id != self.profile_id
            or self.occurrence.profile_id != self.profile_id
            or self.occurrence.schedule_id != self.schedule.policy.id
            or self.authorization.status != "ACTIVE"
            or self.occurrence.scheduled_at >= self.authorization.request.expires_at
        ):
            raise ValueError("Scheduled authority scope or validity changed")
        return self

    @property
    def fingerprint(self) -> str:
        return authority_fingerprint(self.model_dump(mode="json"))


class ScheduledApplicationApproval(ScheduledApplicationPreviewRequest):
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["AUTHORIZE THIS SCHEDULED APPLICATION"]


class ScheduledApplicationCommand(AuthorityModel):
    expected_revision: int = Field(ge=1)


class ScheduledApplicationGrant(AuthorityModel):
    id: UUID
    revision: int = Field(ge=1)
    state: Literal[
        "PENDING",
        "ADMITTED",
        "REVOKED",
        "REVIEW_REQUIRED",
        "BLOCKED",
        "UNCERTAIN",
        "BUDGET_REACHED",
    ]
    preview: ScheduledApplicationPreview
    issued_at: datetime
    updated_at: datetime
    report: ApplicationRunReport | None = None
    admission_id: UUID | None = None
    reason: str | None = Field(default=None, max_length=120)

    _aware = field_validator("issued_at", "updated_at")(require_aware)

    @model_validator(mode="after")
    def exact_report(self) -> "ScheduledApplicationGrant":
        if self.updated_at < self.issued_at or (
            self.report is not None
            and self.report.authorization_id != self.preview.authorization.id
        ):
            raise ValueError("Scheduled report scope changed")
        if (self.state == "PENDING" and self.admission_id is not None) or (
            (self.state == "ADMITTED" or self.report is not None) and self.admission_id is None
        ):
            raise ValueError("Scheduled admission identity is inconsistent")
        if self.state in {"REVIEW_REQUIRED", "UNCERTAIN", "BUDGET_REACHED"} and self.report is None:
            raise ValueError("Terminal scheduled execution requires a report")
        if self.report is not None and (
            (self.state != "REVOKED" and self.state != self.report.status)
            or not 0 <= self.report.verified_steps <= self.preview.authorization.request.max_steps
        ):
            raise ValueError("Scheduled report status or step count differs")
        if self.state in {"PENDING", "ADMITTED"} and self.report is not None:
            raise ValueError("Unfinished schedule cannot contain a terminal report")
        return self


class ScheduledApplicationReview(AuthorityModel):
    preview: ScheduledApplicationPreview
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")


class ScheduledApplicationGrantView(ScheduledApplicationGrant):
    current_runtime: bool
