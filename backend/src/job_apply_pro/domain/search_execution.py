"""One-page search-only admission. Never application or generic browser authority."""

from datetime import datetime
from enum import StrEnum
from typing import Literal, Protocol
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from job_apply_pro.domain.browser import BrowserAuthorityContext, BrowserEngine
from job_apply_pro.domain.recurring_workflows import require_aware
from job_apply_pro.domain.search_policy import (
    SearchFilterAssessment,
    SearchListingEvidence,
    SearchPolicyReference,
    StoredAccountBinding,
    StoredSearchPolicy,
    StrictModel,
    exact_origin,
)

SEARCH_WORKFLOW_PREFIX = "saved-search:"


def is_search_workflow(workflow_id: str) -> bool:
    return workflow_id.startswith(SEARCH_WORKFLOW_PREFIX)


class SearchExecutionState(StrEnum):
    PREPARED = "PREPARED"
    OPENING = "OPENING"
    AWAITING_ACCOUNT = "AWAITING_ACCOUNT"
    CAPTURING = "CAPTURING"
    COMPLETED = "COMPLETED"
    HELD = "HELD"
    UNCERTAIN = "UNCERTAIN"


class SearchOpenCommand(StrictModel):
    reference: SearchPolicyReference


class SearchOpenApproval(StrictModel):
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["OPEN EXACT SAVED SEARCH"]


class SearchAccountApproval(StrictModel):
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["CAPTURE REVIEWED SEARCH ACCOUNT"]


class SearchSessionScope(StrictModel):
    """Private startup proof, resolved by trusted persisted authority, not HTTP input."""

    execution_id: UUID
    profile_id: UUID
    browser_session_id: UUID
    policy: StoredSearchPolicy
    account: StoredAccountBinding

    @property
    def workflow_id(self) -> str:
        return SEARCH_WORKFLOW_PREFIX + str(self.execution_id)

    @model_validator(mode="after")
    def exact_binding(self) -> "SearchSessionScope":
        p, b = self.policy.policy, self.account.binding
        if (
            p.profile_id != self.profile_id
            or b.profile_id != self.profile_id
            or p.account_binding_id != b.id
            or p.account_binding_revision != self.account.revision
            or p.portal != b.portal
            or not p.saved_search_url
            or exact_origin(p.saved_search_url) not in b.allowed_origins
            or not p.enabled
            or not b.enabled
        ):
            raise ValueError("Exact enabled search policy and account pins are required")
        return self


class SearchSessionAuthority(Protocol):
    def validate_search_session(self, scope: SearchSessionScope) -> None: ...


class SearchAccountReview(StrictModel):
    authority_context: BrowserAuthorityContext
    source_url: str = Field(max_length=2000)
    page_fingerprint: str = Field(min_length=1, max_length=200)
    page_title: str = Field(max_length=500)
    observed_at: datetime
    expires_at: datetime
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")

    @field_validator("observed_at", "expires_at")
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        return require_aware(value)


class SearchResultListing(StrictModel):
    evidence: SearchListingEvidence
    assessment: SearchFilterAssessment


class LiveSearchResult(StrictModel):
    mode: Literal["REVIEWED_SINGLE_PAGE"] = "REVIEWED_SINGLE_PAGE"
    policy_id: UUID
    policy_revision: int = Field(ge=1)
    account_binding_id: UUID
    account_binding_revision: int = Field(ge=1)
    browser_session_id: UUID
    browser_engine: BrowserEngine
    browser_profile_name: str = Field(max_length=80)
    source_url: str = Field(max_length=2000)
    page_fingerprint: str = Field(min_length=1, max_length=200)
    captured_at: datetime
    observation_sequence: int = Field(ge=1)
    authority_context: BrowserAuthorityContext
    pages_observed: Literal[1] = 1
    listings: list[SearchResultListing] = Field(max_length=100)
    truncated: bool
    holds: list[Literal["UNKNOWN_FILTER_EVIDENCE", "PAGINATION_NOT_AUTHORIZED", "RESULT_LIMIT"]] = (
        Field(max_length=3)
    )
    applications_created: Literal[0] = 0

    @field_validator("captured_at")
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        return require_aware(value)


class SearchExecutionRecord(StrictModel):
    id: UUID
    profile_id: UUID
    revision: int = Field(ge=1)
    state: SearchExecutionState
    scope: SearchSessionScope
    runtime_epoch: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    profile_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    open_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    account_review: SearchAccountReview | None = None
    result: LiveSearchResult | None = None
    hold_reason: str | None = Field(default=None, max_length=100)

    @field_validator("created_at", "updated_at", "expires_at")
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        return require_aware(value)

    @model_validator(mode="after")
    def integrity(self) -> "SearchExecutionRecord":
        if self.id != self.scope.execution_id or self.profile_id != self.scope.profile_id:
            raise ValueError("Search execution scope differs")
        if self.updated_at < self.created_at or self.expires_at <= self.created_at:
            raise ValueError("Search execution timestamps differ")
        if self.account_review is not None and (
            self.account_review.source_url != self.scope.policy.policy.saved_search_url
            or self.account_review.authority_context.current_url_fingerprint is None
        ):
            raise ValueError("Account review is outside exact saved search scope")
        if (
            self.state in {SearchExecutionState.CAPTURING, SearchExecutionState.COMPLETED}
            and self.account_review is None
        ):
            raise ValueError("Capture requires an exact account review")
        if self.state == SearchExecutionState.COMPLETED and self.result is None:
            raise ValueError("Completed search requires persisted results")
        if self.result is not None and (
            self.result.policy_id != self.scope.policy.policy.id
            or self.result.policy_revision != self.scope.policy.revision
            or self.result.account_binding_id != self.scope.account.binding.id
            or self.result.account_binding_revision != self.scope.account.revision
            or self.result.browser_session_id != self.scope.browser_session_id
            or self.result.browser_engine != self.scope.account.binding.browser_engine
            or self.result.browser_profile_name != self.scope.account.binding.browser_profile_name
            or self.result.source_url != self.scope.policy.policy.saved_search_url
            or self.account_review is None
            or self.result.authority_context != self.account_review.authority_context
            or self.result.page_fingerprint != self.account_review.page_fingerprint
            or self.result.captured_at < self.account_review.observed_at
            or self.result.captured_at > self.account_review.expires_at
            or len(self.result.listings) > self.scope.policy.policy.max_results
            or len({x.evidence.canonical_url for x in self.result.listings})
            != len(self.result.listings)
            or any(
                x.evidence.portal != self.scope.policy.policy.portal
                or x.evidence.page_fingerprint != self.result.page_fingerprint
                or exact_origin(x.evidence.canonical_url)
                not in self.scope.account.binding.allowed_origins
                or x.assessment.eligible != (x.assessment.outcome == "MATCH")
                for x in self.result.listings
            )
        ):
            raise ValueError("Search result provenance differs")
        return self


class SearchExecutionView(StrictModel):
    id: UUID
    profile_id: UUID
    revision: int
    state: SearchExecutionState
    scope: SearchSessionScope
    open_review_fingerprint: str
    expires_at: datetime
    account_review: SearchAccountReview | None
    result: LiveSearchResult | None
    hold_reason: str | None
    notice: str = (
        "One reviewed saved search page only. Confirm the visible existing account separately "
        "before capture. No pagination, form filling, job import or application submission."
    )
