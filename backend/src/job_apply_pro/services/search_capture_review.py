"""Bounded review of existing captured evidence. No worker, network or writes."""

from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID

from job_apply_pro.domain.browser import BrowserSessionSnapshot, BrowserSessionState
from job_apply_pro.domain.portals import (
    PortalInterventionReason,
    SupervisedPortalRunSnapshot,
    SupervisedPortalRunState,
)
from job_apply_pro.domain.search_policy import CapturedSearchReviewCommand
from job_apply_pro.domain.workbench import WorkflowRunSnapshot
from job_apply_pro.services.search_discovery import FilteredSearchListing, SearchDiscoveryResult
from job_apply_pro.services.search_filtering import assess_filters
from job_apply_pro.services.search_observation import observe_search_page
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository


class CaptureReader(Protocol):
    def get_capture(
        self, run_id: str, session_id: str
    ) -> tuple[SupervisedPortalRunSnapshot, BrowserSessionSnapshot, WorkflowRunSnapshot]: ...


class CapturedSearchReviewResult(SearchDiscoveryResult):
    mode: Literal["CACHED_CAPTURE_ONLY"] = "CACHED_CAPTURE_ONLY"
    source_url: str
    page_fingerprint: str
    captured_at: datetime
    navigation_performed: Literal[False] = False
    applications_created: Literal[0] = 0


class SearchCaptureReviewService:
    def __init__(self, policies: SearchPolicyRepository, captures: CaptureReader):
        self.policies = policies
        self.captures = captures

    def review(
        self, profile_id: UUID, command: CapturedSearchReviewCommand, *, now: datetime | None = None
    ) -> CapturedSearchReviewResult:
        stored, account = self.policies.resolve(profile_id, command.reference)
        policy, binding = stored.policy, account.binding
        before = self.captures.get_capture(str(command.run_id), str(command.browser_session_id))
        run, browser, workflow = before
        observation = browser.observation
        if (
            policy.saved_search_url is None
            or run.id != str(command.run_id)
            or run.browser_session_id != browser.id
            or browser.id != str(command.browser_session_id)
            or run.workflow_id != browser.workflow_id
            or workflow.workflow_id != run.workflow_id
            or workflow.profile_id != str(profile_id)
            or run.portal != policy.portal
            or browser.engine != binding.browser_engine
            or browser.profile_name != binding.browser_profile_name
            or not set(binding.allowed_origins).issubset(browser.allowed_origins)
            or not set(binding.allowed_origins).issubset(run.allowed_origins)
            or browser.state != BrowserSessionState.USER_TAKEOVER
            or run.state != SupervisedPortalRunState.AWAITING_USER
            or run.intervention_reasons != [PortalInterventionReason.USER_TAKEOVER]
            or observation is None
            or observation.page_fingerprint != command.page_fingerprint
            or run.page_fingerprint != command.page_fingerprint
            or observation.url != policy.saved_search_url
            or browser.current_url != observation.url
            or run.current_url != observation.url
        ):
            raise RecurringWorkflowConflictError(
                "Saved search and captured candidate context differ"
            )
        page = observe_search_page(observation, binding, now=now or datetime.now(UTC))
        listings = [
            FilteredSearchListing(evidence=item, assessment=assess_filters(policy.filters, item))
            for item in page.listings[: policy.max_results]
        ]
        self.policies.resolve(profile_id, command.reference)
        after = self.captures.get_capture(str(command.run_id), str(command.browser_session_id))
        if any(a.model_dump() != b.model_dump() for a, b in zip(before, after, strict=True)):
            raise RecurringWorkflowConflictError("Captured search changed during review")
        return CapturedSearchReviewResult(
            policy_id=policy.id,
            policy_revision=stored.revision,
            pages_observed=1,
            listings=listings,
            truncated=len(page.listings) > policy.max_results or bool(page.next_url),
            source_url=page.source_url,
            page_fingerprint=page.page_fingerprint,
            captured_at=observation.observed_at,
        )
