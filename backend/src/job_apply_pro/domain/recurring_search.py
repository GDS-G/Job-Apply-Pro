"""Explicit standing read-only saved-search authority, separate from applications."""

from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from job_apply_pro.domain.recurring_workflows import (
    DailyWorkflowSchedule,
    PlannedOccurrence,
    require_aware,
)
from job_apply_pro.domain.search_execution import SearchResultListing, SearchSessionScope
from job_apply_pro.domain.search_policy import SearchPolicyReference, StrictModel, exact_origin

NOTICE = (
    "Read-only first-page discovery while this app remains open. No catch-up backlog; "
    "only today's due occurrence runs. At most 20 searches per candidate per UTC day. "
    "Account, policy, profile changes, restart, challenges and uncertainty hold execution. "
    "No login, pagination, application approval, form filling or submission is authorized."
)


class RecurringSearchCommand(StrictModel):
    source_execution_id: UUID
    time_zone: str
    hour: int = Field(ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)
    weekdays: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    expires_at: datetime
    max_runs: int = Field(default=7, ge=1, le=31)
    max_results_per_run: int = Field(default=20, ge=1, le=100)
    _aware = field_validator("expires_at")(require_aware)


class RecurringSearchApproval(StrictModel):
    expected_revision: int = Field(ge=1)
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["ALLOW RECURRING READ ONLY SEARCH"]


class RecurringSearchControl(StrictModel):
    expected_revision: int = Field(ge=1)
    action: Literal["PAUSE", "REVOKE"]


class RecurringSearchGrant(StrictModel):
    id: UUID
    profile_id: UUID
    revision: int = Field(ge=1)
    state: Literal["PREVIEW", "ACTIVE", "PAUSED", "REVOKED", "HELD", "EXHAUSTED"]
    source_execution_id: UUID
    scope: SearchSessionScope
    schedule: DailyWorkflowSchedule
    account_context_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    candidate_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    runtime_epoch: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    created_at: datetime
    review_expires_at: datetime
    expires_at: datetime
    max_runs: int = Field(ge=1, le=31)
    max_results_per_run: int = Field(ge=1, le=100)
    hold_reason: str | None = None
    notice: str = NOTICE
    _aware = field_validator("created_at", "review_expires_at", "expires_at")(require_aware)

    @model_validator(mode="after")
    def pins(self) -> "RecurringSearchGrant":
        if (
            self.source_execution_id != self.scope.execution_id
            or self.profile_id != self.scope.profile_id
            or self.schedule.profile_id != self.profile_id
            or self.schedule.id != self.scope.policy.policy.id
            or not self.schedule.enabled
            or self.schedule.max_catch_up_days != 0
            or self.schedule.max_jobs_per_run != self.max_results_per_run
            or self.schedule.search_policies
            != (
                SearchPolicyReference(
                    policy_id=self.scope.policy.policy.id, revision=self.scope.policy.revision
                ),
            )
            or self.review_expires_at > self.created_at + timedelta(minutes=5)
            or self.scope.policy.policy.max_pages != 1
            or self.max_results_per_run > self.scope.policy.policy.max_results
            or not self.created_at < self.review_expires_at <= self.expires_at
            or self.expires_at > self.created_at + timedelta(days=31)
        ):
            raise ValueError("Recurring search pins or bounds differ")
        return self


class RecurringSearchListing(SearchResultListing):
    canonical_identity: str = Field(pattern=r"^[a-f0-9]{64}$")
    disposition: Literal["NEW_ELIGIBLE", "DUPLICATE", "NO_MATCH", "UNKNOWN"]


class RecurringSearchOccurrence(StrictModel):
    id: str = Field(pattern=r"^[a-f0-9]{64}$")
    grant_id: UUID
    profile_id: UUID
    occurrence: PlannedOccurrence
    scope: SearchSessionScope
    state: Literal["CLAIMED", "COMPLETED", "HELD", "UNCERTAIN"]
    claimed_at: datetime
    completed_at: datetime | None = None
    listings: list[RecurringSearchListing] = Field(default_factory=list, max_length=100)
    page_fingerprint: str | None = None
    truncated: bool = False
    hold_reason: str | None = None
    applications_created: Literal[0] = 0
    _aware = field_validator("claimed_at")(require_aware)

    @field_validator("completed_at")
    @classmethod
    def completion_aware(cls, value: datetime | None) -> datetime | None:
        return require_aware(value) if value is not None else None

    @model_validator(mode="after")
    def pins(self) -> "RecurringSearchOccurrence":
        if (
            self.id != self.occurrence.id
            or self.profile_id != self.occurrence.profile_id
            or self.profile_id != self.scope.profile_id
            or self.occurrence.schedule_id != self.scope.policy.policy.id
            or (
                self.state == "COMPLETED"
                and (not self.page_fingerprint or self.completed_at is None)
            )
        ):
            raise ValueError("Occurrence provenance differs")
        if (
            (self.completed_at is not None and self.completed_at < self.claimed_at)
            or (
                self.state == "CLAIMED"
                and (
                    self.completed_at is not None
                    or self.listings
                    or self.page_fingerprint
                    or self.hold_reason
                )
            )
            or (self.state != "COMPLETED" and self.listings)
            or (self.state != "CLAIMED" and self.completed_at is None)
            or len(self.listings) > self.scope.policy.policy.max_results
            or len({item.canonical_identity for item in self.listings}) != len(self.listings)
            or len({item.evidence.canonical_url for item in self.listings}) != len(self.listings)
        ):
            raise ValueError("Occurrence terminal evidence differs")
        from job_apply_pro.portals.board_adapters import BoardAdapter
        from job_apply_pro.services.search_execution import fingerprint
        from job_apply_pro.services.search_filtering import assess_filters

        adapter = BoardAdapter(self.scope.policy.policy.portal)
        for item in self.listings:
            outcome = item.assessment.outcome.value
            if (
                item.evidence.portal != self.scope.policy.policy.portal
                or item.evidence.page_fingerprint != self.page_fingerprint
                or exact_origin(item.evidence.canonical_url)
                not in self.scope.account.binding.allowed_origins
                or adapter.identify_job(item.evidence.canonical_url).canonical_url
                != item.evidence.canonical_url
                or item.canonical_identity
                != fingerprint(
                    {"profile_id": str(self.profile_id), "url": item.evidence.canonical_url}
                )
                or item.assessment
                != assess_filters(self.scope.policy.policy.filters, item.evidence)
                or item.assessment.eligible != (outcome == "MATCH")
                or (outcome == "MATCH" and item.disposition not in {"NEW_ELIGIBLE", "DUPLICATE"})
                or (outcome != "MATCH" and item.disposition != outcome)
            ):
                raise ValueError("Occurrence listing provenance differs")
        return self


def recurring_search_review_fingerprint(grant: RecurringSearchGrant) -> str:
    """Stable review of all pins/bounds, independent of subsequent lifecycle state."""
    from job_apply_pro.services.search_execution import fingerprint

    payload = grant.model_dump(mode="json", exclude={"review_fingerprint"})
    payload.update(state="PREVIEW", revision=1, hold_reason=None)
    return fingerprint(payload)
