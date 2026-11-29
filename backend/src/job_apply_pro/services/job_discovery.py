from typing import Protocol

from job_apply_pro.domain.job_discovery import (
    LINKEDIN_SOURCE,
    GreenhouseImportRequest,
    GreenhouseImportResult,
    GreenhouseReviewRequest,
    LinkedInImportRequest,
    LinkedInImportResult,
    LinkedInSavedJobReview,
    linkedin_content_fingerprint,
)
from job_apply_pro.domain.portals import (
    LinkedInJobPostingReview,
    PortalKind,
    SupervisedPortalRunSnapshot,
    SupervisedPortalRunState,
)
from job_apply_pro.portals.greenhouse import (
    GreenhousePublicBoardClient,
    GreenhouseSourceUnavailableError,
)
from job_apply_pro.storage.job_discovery_repository import (
    GreenhouseDiscoveryRepository,
    GreenhouseImportConflictError,
    LinkedInDiscoveryRepository,
    LinkedInImportConflictError,
)


class GreenhouseDiscoveryService:
    def __init__(
        self,
        repository: GreenhouseDiscoveryRepository,
        client: GreenhousePublicBoardClient,
    ) -> None:
        self._repository = repository
        self._client = client

    def import_job(self, command: GreenhouseImportRequest) -> GreenhouseImportResult:
        if not self._repository.profile_exists(command.profile_id):
            raise GreenhouseImportConflictError("Select an existing local profile before importing")
        # Deliberately construct a public-only command; candidate identifiers never
        # enter the provider client or its network request arguments.
        try:
            review = self._client.review_job(
                GreenhouseReviewRequest(
                    board_token=command.board_token,
                    posting_id=command.posting_id,
                )
            )
        except GreenhouseSourceUnavailableError:
            return GreenhouseImportResult(
                outcome="SOURCE_UNAVAILABLE",
                notice="The posting is no longer available for public import.",
            )
        if review.review_fingerprint != command.review_fingerprint:
            return GreenhouseImportResult(
                outcome="STALE_REVIEW",
                notice="The public posting changed since this preview. "
                "Review it again before saving.",
            )
        return self._repository.import_reviewed(command.profile_id, review)


class LinkedInPostingReviewer(Protocol):
    def get(self, run_id: str) -> SupervisedPortalRunSnapshot: ...

    def review_linkedin_job_posting(self, run_id: str) -> LinkedInJobPostingReview: ...


class LinkedInDiscoveryService:
    """Save a locally reviewed capture; no provider navigation or application action."""

    def __init__(
        self, repository: LinkedInDiscoveryRepository, reviewer: LinkedInPostingReviewer
    ) -> None:
        self._repository = repository
        self._reviewer = reviewer

    def _run(self, run_id: str) -> SupervisedPortalRunSnapshot:
        run = self._reviewer.get(run_id)
        if (
            run.id != run_id
            or run.portal is not PortalKind.LINKEDIN
            or run.state
            in {
                SupervisedPortalRunState.STOPPED,
                SupervisedPortalRunState.SUBMISSION_CONFIRMED,
            }
        ):
            raise LinkedInImportConflictError("Select an active captured LinkedIn job-detail run")
        return run

    def _source(self, run: SupervisedPortalRunSnapshot) -> LinkedInSavedJobReview:
        # The existing v0.83 reviewer proves takeover, fresh observations, exact
        # canonical URL/id/H1, bounded complete unique JobPosting metadata and hash.
        review = self._reviewer.review_linkedin_job_posting(run.id)
        current = self._run(run.id)
        if (
            current.workflow_id != run.workflow_id
            or current.browser_session_id != run.browser_session_id
            or current.page_fingerprint != run.page_fingerprint
            or current.current_url != run.current_url
            or review.run_id != run.id
            or review.browser_session_id != run.browser_session_id
            or review.page_fingerprint != run.page_fingerprint
            or str(review.source_url) != run.current_url
        ):
            raise LinkedInImportConflictError(
                "LinkedIn capture changed during review; review again"
            )
        payload: dict[str, object] = {
            "source_kind": LINKEDIN_SOURCE,
            "policy_version": "reviewed-linkedin-source/1",
            "normalizer_version": review.policy_version,
            "external_id": review.external_id,
            "title": review.title,
            "employer": review.employer,
            "location": review.location,
            "description": review.description,
            "description_hash": review.description_hash,
            "source_url": str(review.source_url),
            "qualification_status": "NOT_EVALUATED",
        }
        return LinkedInSavedJobReview.model_validate(
            {
                **payload,
                "content_fingerprint": linkedin_content_fingerprint(payload),
                "capture": {
                    "run_id": review.run_id,
                    "workflow_id": run.workflow_id,
                    "browser_session_id": review.browser_session_id,
                    "page_fingerprint": review.page_fingerprint,
                    "captured_at": review.captured_at,
                    "review_fingerprint": review.review_fingerprint,
                    "identity_review_fingerprint": review.identity_review_fingerprint,
                },
            }
        )

    def preview_source(self, run_id: str) -> LinkedInSavedJobReview:
        run = self._run(run_id)
        if self._repository.profile_for_workflow(run.workflow_id) is None:
            raise LinkedInImportConflictError("Captured workflow has no local profile")
        return self._source(run)

    def import_job(self, run_id: str, command: LinkedInImportRequest) -> LinkedInImportResult:
        if not self._repository.profile_exists(command.profile_id):
            raise LinkedInImportConflictError("Select an existing local profile before importing")
        run = self._run(run_id)
        # Reject profile/workflow/session/page confusion before any fresh observation.
        if (
            run.workflow_id != command.workflow_id
            or self._repository.profile_for_workflow(run.workflow_id) != command.profile_id
            or run.browser_session_id != command.browser_session_id
            or run.page_fingerprint != command.page_fingerprint
        ):
            raise LinkedInImportConflictError("Selected profile or capture changed; review again")
        source = self._source(run)
        if source.content_fingerprint != command.content_fingerprint:
            return LinkedInImportResult(
                outcome="STALE_REVIEW",
                notice="LinkedIn posting content changed since preview. "
                "Review again before saving.",
            )
        return self._repository.import_reviewed(command.profile_id, source)
