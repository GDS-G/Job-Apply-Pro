"""Production discovery boundary, separate from the offline fixture executor.

Caller must supply an independently authorized observer. Configuration and this
coordinator neither authorize navigation nor launch a browser/session.
"""

from collections.abc import Callable, Sequence
from typing import Protocol
from uuid import UUID

from job_apply_pro.domain.browser import BrowserProfileSnapshot, BrowserProfileState
from job_apply_pro.domain.search_policy import (
    ProviderAccountBinding,
    SearchFilterAssessment,
    SearchListingEvidence,
    SearchPolicy,
    SearchPolicyReference,
    StrictModel,
    exact_origin,
)
from job_apply_pro.services.search_filtering import assess_filters
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository


def validate_browser_binding(
    binding: ProviderAccountBinding, profiles: Sequence[BrowserProfileSnapshot]
) -> None:
    matches = [
        p
        for p in profiles
        if p.engine == binding.browser_engine and p.profile_name == binding.browser_profile_name
    ]
    if len(matches) != 1 or matches[0].state != BrowserProfileState.AVAILABLE:
        raise RecurringWorkflowConflictError("Existing browser profile is unavailable or busy")
    if not set(binding.allowed_origins).issubset(matches[0].allowed_origins):
        raise RecurringWorkflowConflictError("Browser profile origins changed")


class ObservedSearchPage(StrictModel):
    source_url: str
    page_fingerprint: str
    listings: list[SearchListingEvidence]
    next_url: str | None = None


class SearchObserver(Protocol):
    def observe(
        self,
        policy: SearchPolicy,
        binding: ProviderAccountBinding,
        url: str,
        remaining_results: int,
    ) -> ObservedSearchPage: ...


class FilteredSearchListing(StrictModel):
    evidence: SearchListingEvidence
    assessment: SearchFilterAssessment


class SearchDiscoveryResult(StrictModel):
    policy_id: UUID
    policy_revision: int
    pages_observed: int
    listings: list[FilteredSearchListing]
    truncated: bool


class SearchDiscoveryCoordinator:
    def __init__(
        self,
        repository: SearchPolicyRepository,
        profiles: Callable[[], Sequence[BrowserProfileSnapshot]],
        observer: SearchObserver,
    ):
        self.repository = repository
        self.profiles = profiles
        self.observer = observer

    def discover(self, profile_id: UUID, reference: SearchPolicyReference) -> SearchDiscoveryResult:
        stored, account = self.repository.resolve(profile_id, reference)
        policy, binding = stored.policy, account.binding
        validate_browser_binding(binding, self.profiles())
        url: str | None = policy.saved_search_url or (
            f"https://boards-api.greenhouse.io/v1/boards/{policy.greenhouse_board_token}/jobs"
        )
        visited: set[str] = set()
        seen: set[str] = set()
        listings: list[FilteredSearchListing] = []
        truncated = False
        while url and len(visited) < policy.max_pages and len(listings) < policy.max_results:
            # Recheck pins/lifecycle before every observer call, including pagination.
            self.repository.resolve(profile_id, reference)
            validate_browser_binding(binding, self.profiles())
            if url in visited or exact_origin(url) not in binding.allowed_origins:
                raise RecurringWorkflowConflictError("Pagination escaped the bound search scope")
            visited.add(url)
            page = self.observer.observe(policy, binding, url, policy.max_results - len(listings))
            if page.source_url != url or not page.page_fingerprint:
                raise RecurringWorkflowConflictError("Observed search page identity changed")
            for evidence in page.listings:
                if (
                    evidence.portal != policy.portal
                    or evidence.page_fingerprint != page.page_fingerprint
                    or exact_origin(evidence.canonical_url) not in binding.allowed_origins
                ):
                    raise RecurringWorkflowConflictError("Listing evidence escaped the bound page")
                if evidence.canonical_url in seen:
                    continue
                if len(listings) == policy.max_results:
                    truncated = True
                    break
                seen.add(evidence.canonical_url)
                listings.append(
                    FilteredSearchListing(
                        evidence=evidence, assessment=assess_filters(policy.filters, evidence)
                    )
                )
            url = page.next_url
        return SearchDiscoveryResult(
            policy_id=policy.id,
            policy_revision=stored.revision,
            pages_observed=len(visited),
            listings=listings,
            truncated=truncated or bool(url),
        )
