"""Capture-guarded additive persistence using the existing immutable source transaction."""

import hashlib
import json

from pydantic import ValidationError
from sqlalchemy import select, update

from job_apply_pro.domain.board_adapters import BoardStage
from job_apply_pro.domain.board_discovery import BoardImportResult, BoardSavedJobReview
from job_apply_pro.domain.browser import BrowserObservation
from job_apply_pro.domain.job_discovery import GreenhouseImportResult, ReviewedJobSource
from job_apply_pro.portals.board_adapters import BoardAdapter, BoardAdapterError
from job_apply_pro.storage.job_discovery_repository import (
    CHANGED_NOTICE,
    GreenhouseImportConflictError,
    _ReviewedJobDiscoveryRepository,
)
from job_apply_pro.storage.models import (
    ApplicationRow,
    BrowserSessionRow,
    JobDiscoverySnapshotRow,
    JobRow,
    SupervisedPortalRunRow,
)
from job_apply_pro.storage.repositories import ApplicationRepository, JobRepository


class BoardImportConflictError(GreenhouseImportConflictError):
    pass


class BoardDiscoveryRepository(_ReviewedJobDiscoveryRepository):
    def _guard_board_capture(self, profile_id: str, review: BoardSavedJobReview) -> None:
        capture = review.capture
        result = self._session.connection().execute(
            update(ApplicationRow)
            .where(
                ApplicationRow.workflow_id == capture.workflow_id,
                ApplicationRow.profile_id == profile_id,
            )
            .values(updated_at=ApplicationRow.updated_at)
        )
        if result.rowcount != 1:
            raise BoardImportConflictError("Captured workflow does not belong to this profile")
        self._session.expire_all()
        run = self._session.get(SupervisedPortalRunRow, capture.run_id)
        browser = self._session.get(BrowserSessionRow, capture.browser_session_id)
        if (
            run is None
            or browser is None
            or run.portal != review.portal.value
            or run.state in {"STOPPED", "SUBMISSION_CONFIRMED", "SUBMISSION_UNCERTAIN"}
            or run.workflow_id != capture.workflow_id
            or run.browser_session_id != capture.browser_session_id
            or run.page_fingerprint != capture.page_fingerprint
            or browser.workflow_id != capture.workflow_id
            or browser.state != "USER_TAKEOVER"
            or browser.current_url != run.current_url
            or set(browser.allowed_origins_json) != set(run.allowed_origins_json)
            or browser.last_observation_json is None
        ):
            raise BoardImportConflictError("Captured board source changed; review it again")
        try:
            observation = BrowserObservation.model_validate(browser.last_observation_json)
            assessment = BoardAdapter(review.portal).assess(observation)
        except (ValidationError, BoardAdapterError):
            raise BoardImportConflictError(
                "Persisted board observation is incomplete or changed"
            ) from None
        posting = assessment.posting
        expected = hashlib.sha256(
            json.dumps(
                {
                    "run_id": run.id,
                    "browser_session_id": run.browser_session_id,
                    "workflow_id": run.workflow_id,
                    "captured_at": observation.observed_at.isoformat(),
                    "assessment": assessment.model_dump(mode="json"),
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        if (
            observation.url != run.current_url
            or observation.page_fingerprint != capture.page_fingerprint
            or observation.origin not in run.allowed_origins_json
            or observation.observed_at != capture.captured_at
            or assessment.stage is not BoardStage.JOB_DETAIL
            or posting is None
            or assessment.assessment_fingerprint != capture.assessment_fingerprint
            or expected != capture.review_fingerprint
            or posting.external_id != review.external_id
            or posting.title != review.title
            or posting.employer != review.employer
            or posting.location != review.location
            or posting.description != review.description
            or str(posting.source_url) != review.source_url
        ):
            raise BoardImportConflictError("Captured board evidence changed before local save")

    def _import_owned(
        self,
        profile_id: str,
        review: ReviewedJobSource,
        source: str,
        identity: str,
        content_fingerprint: str,
    ) -> GreenhouseImportResult:
        if not isinstance(review, BoardSavedJobReview):
            raise BoardImportConflictError("Generic board import requires a captured board source")
        try:
            BoardSavedJobReview.model_validate(review.model_dump(mode="json"))
        except ValidationError:
            raise BoardImportConflictError("Captured board source is inconsistent") from None
        self._guard_board_capture(profile_id, review)
        row = self._session.scalar(
            select(JobRow).where(JobRow.source == source, JobRow.external_id == identity)
        )
        if row is not None:
            saved = self._session.get(JobDiscoverySnapshotRow, row.id)
            consistent = False
            if saved is not None:
                try:
                    prior = BoardSavedJobReview.model_validate(saved.review_json)
                    consistent = (
                        prior.content_fingerprint == content_fingerprint
                        and prior.source_kind == source
                        and prior.external_id == identity
                        and row.title == prior.title
                        and row.employer == prior.employer
                        and row.location == prior.location
                        and row.source_url == prior.source_url
                        and row.description_hash == prior.description_hash
                    )
                except ValidationError:
                    pass
            if not consistent:
                self._session.rollback()
                return GreenhouseImportResult(
                    outcome="SOURCE_CHANGED",
                    job=JobRepository(self._session).get(row.id),
                    notice=CHANGED_NOTICE,
                )
        return super()._import_owned(profile_id, review, source, identity, content_fingerprint)

    def import_reviewed(self, profile_id: str, review: BoardSavedJobReview) -> BoardImportResult:
        try:
            result = self._save(
                profile_id,
                review,
                review.source_kind,
                review.external_id,
                review.content_fingerprint,
            )
        except GreenhouseImportConflictError as error:
            raise BoardImportConflictError(str(error)) from None
        application = (
            ApplicationRepository(self._session).get(result.workflow.application_id)
            if result.workflow is not None
            else None
        )
        return BoardImportResult.model_validate(
            {
                **result.model_dump(),
                "application": application,
                "notice": result.notice
                if result.outcome == "SOURCE_CHANGED"
                else (
                    "Reviewed board source saved locally. Qualification has not been evaluated. "
                    "No candidate information sent and no application submitted."
                ),
            }
        )
