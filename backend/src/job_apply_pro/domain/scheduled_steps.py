"""Explicit one-step scheduling grants, never whole-application consent."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from job_apply_pro.domain.full_application_execution import FullApplicationStepApproval
from job_apply_pro.domain.recurring_configuration import RecurringConfiguration
from job_apply_pro.domain.recurring_workflows import require_aware


class ScheduledStepGrantRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    id: UUID
    profile_id: UUID
    schedule_id: UUID
    schedule_revision: int = Field(ge=1)
    budget_revision: int = Field(ge=1)
    source_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    approval: FullApplicationStepApproval
    expires_at: datetime
    confirmation_phrase: Literal["AUTHORIZE THIS SCHEDULED STEP"]
    _aware = field_validator("expires_at")(require_aware)


class ScheduledStepGrant(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    request: ScheduledStepGrantRequest
    revision: int = Field(ge=1)
    revoked: bool = False
    retirement_reason: (
        Literal["USER_REVOKED", "STALE_CONTEXT", "INTERVENTION_REQUIRED", "EXPIRED"] | None
    ) = None
    canonical_identity: str = Field(pattern=r"^[a-f0-9]{64}$")
    issued_at: datetime
    _aware = field_validator("issued_at")(require_aware)

    @model_validator(mode="after")
    def retirement_requires_revocation(self) -> "ScheduledStepGrant":
        if self.retirement_reason is not None and not self.revoked:
            raise ValueError("Retirement reason requires revocation")
        return self


class ScheduledStepCommand(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    grant_id: UUID
    expected_revision: int = Field(ge=1)


class ScheduledStepReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    grant_id: UUID
    occurrence_id: str
    status: Literal["ADMITTED", "VERIFIED_CAPTURE_REQUIRED", "UNCERTAIN", "BLOCKED"]
    submission_attempted: Literal[False] = False
    submission_confirmed: Literal[False] = False
    observed_at: datetime
    _aware = field_validator("observed_at")(require_aware)


class ScheduledStepContext(BaseModel):
    profile_id: UUID
    source_review_fingerprint: str
    configuration: RecurringConfiguration


class ScheduledStepPollingStatus(BaseModel):
    enabled: bool
    revision: int
    available: bool
    requires_open_app: Literal[True] = True
    final_submission_supported: Literal[False] = False
    active_step_count: int
    last_error: str | None = None


class ScheduledStepPollingUpdate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    enabled: bool
    expected_revision: int = Field(ge=1)
    confirmation_phrase: Literal["ENABLE SCHEDULED STEP POLLING", "DISABLE SCHEDULED STEP POLLING"]

    @model_validator(mode="after")
    def exact_confirmation(self) -> "ScheduledStepPollingUpdate":
        expected = (
            "ENABLE SCHEDULED STEP POLLING" if self.enabled else "DISABLE SCHEDULED STEP POLLING"
        )
        if self.confirmation_phrase != expected:
            raise ValueError("Polling confirmation does not match the requested state")
        return self
