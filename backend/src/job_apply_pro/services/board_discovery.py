"""Save captured board content locally; no navigation, credentials or application sends."""

import hashlib
from typing import Protocol

from pydantic import ValidationError

from job_apply_pro.domain.board_adapters import BoardStage, SupervisedBoardAssessment
from job_apply_pro.domain.board_discovery import (
    BOARD_SOURCE_BY_PORTAL,
    BoardImportRequest,
    BoardImportResult,
    BoardSavedJobReview,
    board_source_fingerprint,
)
from job_apply_pro.domain.job_discovery import LinkedInImportRequest, LinkedInSavedJobReview
from job_apply_pro.domain.portals import (
    PortalKind,
    SupervisedPortalRunSnapshot,
    SupervisedPortalRunState,
)
from job_apply_pro.services.job_discovery import LinkedInDiscoveryService
from job_apply_pro.storage.board_discovery_repository import (
    BoardDiscoveryRepository,
    BoardImportConflictError,
)


class BoardSourceReviewer(Protocol):
    def get(self, run_id: str) -> SupervisedPortalRunSnapshot: ...
    def review_board_assessment(self, run_id: str) -> SupervisedBoardAssessment: ...


class BoardDiscoveryService:
    def __init__(
        self,
        repository: BoardDiscoveryRepository,
        reviewer: BoardSourceReviewer,
        linkedin: LinkedInDiscoveryService,
    ) -> None:
        self._repository = repository
        self._reviewer = reviewer
        self._linkedin = linkedin

    def _run(self, run_id: str) -> SupervisedPortalRunSnapshot:
        run = self._reviewer.get(run_id)
        if (
            run.id != run_id
            or run.portal not in {*BOARD_SOURCE_BY_PORTAL, PortalKind.LINKEDIN}
            or run.state
            in {
                SupervisedPortalRunState.STOPPED,
                SupervisedPortalRunState.SUBMISSION_CONFIRMED,
                SupervisedPortalRunState.SUBMISSION_UNCERTAIN,
            }
        ):
            raise BoardImportConflictError("Select an active captured board job-detail run")
        return run

    def _source(self, run: SupervisedPortalRunSnapshot) -> BoardSavedJobReview:
        review = self._reviewer.review_board_assessment(run.id)
        current = self._run(run.id)
        assessment = review.assessment
        posting = assessment.posting
        if (
            current.workflow_id != run.workflow_id
            or current.browser_session_id != run.browser_session_id
            or current.portal is not run.portal
            or current.page_fingerprint != run.page_fingerprint
            or current.current_url != run.current_url
            or review.run_id != run.id
            or review.browser_session_id != run.browser_session_id
            or assessment.portal is not run.portal
            or assessment.page_fingerprint != run.page_fingerprint
            or assessment.source_url != run.current_url
        ):
            raise BoardImportConflictError("Board capture changed during review; review again")
        if (
            assessment.stage is not BoardStage.JOB_DETAIL
            or posting is None
            or assessment.job is None
            or posting.external_id != assessment.job.external_id
            or str(posting.source_url) != assessment.job.canonical_url
        ):
            raise BoardImportConflictError(
                "The current board page has no complete source-bound posting"
            )
        capture: dict[str, object] = {
            "run_id": run.id,
            "workflow_id": run.workflow_id,
            "browser_session_id": run.browser_session_id,
            "page_fingerprint": run.page_fingerprint,
            "captured_at": review.model_dump(mode="json")["captured_at"],
            "review_fingerprint": review.review_fingerprint,
            "assessment_fingerprint": assessment.assessment_fingerprint,
        }
        payload: dict[str, object] = {
            "source_kind": BOARD_SOURCE_BY_PORTAL[run.portal],
            "portal": run.portal.value,
            "policy_version": "reviewed-board-source/1",
            "normalizer_version": assessment.policy_version,
            "external_id": posting.external_id,
            "title": posting.title,
            "employer": posting.employer,
            "location": posting.location,
            "description": posting.description,
            "description_hash": hashlib.sha256(posting.description.encode()).hexdigest(),
            "source_url": str(posting.source_url),
            "qualification_status": "NOT_EVALUATED",
        }
        try:
            return BoardSavedJobReview.model_validate(
                {
                    **payload,
                    "content_fingerprint": board_source_fingerprint(payload),
                    "capture": {
                        **capture,
                        "capture_fingerprint": board_source_fingerprint(capture),
                    },
                }
            )
        except ValidationError:
            raise BoardImportConflictError(
                "Captured board source is incomplete or inconsistent"
            ) from None

    def preview_source(self, run_id: str) -> BoardSavedJobReview | LinkedInSavedJobReview:
        run = self._run(run_id)
        if run.portal is PortalKind.LINKEDIN:
            return self._linkedin.preview_source(run_id)
        if self._repository.profile_for_workflow(run.workflow_id) is None:
            raise BoardImportConflictError("Captured workflow has no local profile")
        return self._source(run)

    def import_job(self, run_id: str, command: BoardImportRequest) -> BoardImportResult:
        run = self._run(run_id)
        if run.portal is PortalKind.LINKEDIN:
            result = self._linkedin.import_job(
                run_id, LinkedInImportRequest.model_validate(command.model_dump())
            )
            return BoardImportResult.model_validate(result.model_dump())
        if not self._repository.profile_exists(command.profile_id):
            raise BoardImportConflictError("Select an existing local profile before importing")
        if (
            run.workflow_id != command.workflow_id
            or self._repository.profile_for_workflow(run.workflow_id) != command.profile_id
            or run.browser_session_id != command.browser_session_id
            or run.page_fingerprint != command.page_fingerprint
        ):
            raise BoardImportConflictError("Selected profile or capture changed; review again")
        source = self._source(run)
        if source.content_fingerprint != command.content_fingerprint:
            return BoardImportResult(
                outcome="STALE_REVIEW",
                notice="Board posting content changed since preview; review again before saving.",
            )
        return self._repository.import_reviewed(command.profile_id, source)
