"""One transaction preserves source identity, immutable review, and local application."""

import hashlib
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from job_apply_pro.domain.job_discovery import (
    LINKEDIN_SOURCE,
    SOURCE,
    GreenhouseImportResult,
    GreenhouseJobReview,
    LinkedInImportResult,
    LinkedInSavedJobReview,
    ReviewedJobSource,
)
from job_apply_pro.domain.workflow import WorkflowState, utc_now
from job_apply_pro.storage.models import (
    ApplicationRow,
    BrowserSessionRow,
    CandidateProfileRow,
    JobDiscoverySnapshotRow,
    JobRow,
    SupervisedPortalRunRow,
    WorkflowEventRow,
)
from job_apply_pro.storage.repositories import (
    ApplicationRepository,
    JobRepository,
    WorkbenchRepository,
)

SAVED_NOTICE = (
    "Public listing saved locally for review. Qualification has not been evaluated. "
    "No candidate information sent and no application submitted."
)
CHANGED_NOTICE = (
    "This posting differs from the previously saved immutable source snapshot. "
    "The existing record is preserved; source refresh/update is not supported in this slice."
)


class GreenhouseImportConflictError(ValueError):
    pass


class LinkedInImportConflictError(GreenhouseImportConflictError):
    pass


class _ReviewedJobDiscoveryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def profile_exists(self, profile_id: str) -> bool:
        return self._session.get(CandidateProfileRow, profile_id) is not None

    def profile_for_workflow(self, workflow_id: str) -> str | None:
        return self._session.scalar(
            select(ApplicationRow.profile_id).where(ApplicationRow.workflow_id == workflow_id)
        )

    def _save(
        self,
        profile_id: str,
        review: ReviewedJobSource,
        source: str,
        identity: str,
        content_fingerprint: str,
    ) -> GreenhouseImportResult:
        # Unique job identity and deterministic workflow ID arbitrate concurrent imports.
        # Never use the individually committing generic add methods in this transaction.
        for attempt in range(2):
            try:
                return self._import_owned(profile_id, review, source, identity, content_fingerprint)
            except IntegrityError:
                self._session.rollback()
                if attempt:
                    raise GreenhouseImportConflictError(
                        "Local import conflicted; refresh and retry"
                    ) from None
            except SQLAlchemyError:
                self._session.rollback()
                raise GreenhouseImportConflictError(
                    "Local import is unavailable; refresh and retry"
                ) from None
            except Exception:
                self._session.rollback()
                raise
        raise AssertionError("Import retry exhausted")  # pragma: no cover

    def _guard_capture(self, profile_id: str, review: LinkedInSavedJobReview) -> None:
        capture = review.capture
        # Reserve SQLite's writer before refreshing the captured run. Other local
        # writers cannot replace its profile/session/page between this check and commit.
        result = self._session.connection().execute(
            update(ApplicationRow)
            .where(
                ApplicationRow.workflow_id == capture.workflow_id,
                ApplicationRow.profile_id == profile_id,
            )
            .values(updated_at=ApplicationRow.updated_at)
        )
        if result.rowcount != 1:
            raise LinkedInImportConflictError("Captured workflow does not belong to this profile")
        self._session.expire_all()
        run = self._session.get(SupervisedPortalRunRow, capture.run_id)
        browser = self._session.get(BrowserSessionRow, capture.browser_session_id)
        match = run.current_match_json if run else None
        observation = browser.last_observation_json if browser else None
        if (
            run is None
            or browser is None
            or run.portal != "LINKEDIN"
            or run.state in {"STOPPED", "SUBMISSION_CONFIRMED"}
            or run.workflow_id != capture.workflow_id
            or run.browser_session_id != capture.browser_session_id
            or run.page_fingerprint != capture.page_fingerprint
            or run.current_url != review.source_url
            or browser.workflow_id != capture.workflow_id
            or browser.state != "USER_TAKEOVER"
            or browser.current_url != review.source_url
            or match is None
            or match.get("portal") != "LINKEDIN"
            or match.get("page_type") != "JOB_DETAIL"
            or match.get("capability") != "JOB_EXTRACTION"
            or match.get("page_fingerprint") != capture.page_fingerprint
            or observation is None
            or observation.get("page_fingerprint") != capture.page_fingerprint
            or observation.get("url") != review.source_url
        ):
            raise LinkedInImportConflictError("Captured LinkedIn source changed; review it again")

    def _import_owned(
        self,
        profile_id: str,
        review: ReviewedJobSource,
        source: str,
        identity: str,
        content_fingerprint: str,
    ) -> GreenhouseImportResult:
        if isinstance(review, LinkedInSavedJobReview):
            self._guard_capture(profile_id, review)
        if not self.profile_exists(profile_id):
            raise GreenhouseImportConflictError("Select an existing local profile before importing")
        workflow_id = "discovery-" + str(uuid5(NAMESPACE_URL, f"{source}:{identity}:{profile_id}"))
        row = self._session.scalar(
            select(JobRow).where(
                JobRow.source == source,
                JobRow.external_id == identity,
            )
        )
        now = utc_now()
        if row is not None:
            saved = self._session.get(JobDiscoverySnapshotRow, row.id)
            consistent = saved is not None and saved.review_fingerprint == content_fingerprint
            if consistent and isinstance(review, LinkedInSavedJobReview):
                assert saved is not None
                try:
                    prior = LinkedInSavedJobReview.model_validate(saved.review_json)
                    consistent = (
                        prior.content_fingerprint == content_fingerprint
                        and row.external_id == prior.external_id
                        and row.title == prior.title
                        and row.employer == prior.employer
                        and row.location == prior.location
                        and row.source_url == prior.source_url
                        and row.description_hash == prior.description_hash
                    )
                except ValidationError:
                    consistent = False
            if not consistent:
                self._session.rollback()
                return GreenhouseImportResult(
                    outcome="SOURCE_CHANGED",
                    job=JobRepository(self._session).get(row.id),
                    notice=CHANGED_NOTICE,
                )
        else:
            row = JobRow(
                id=str(uuid4()),
                source=source,
                external_id=identity,
                employer=review.employer,
                title=review.title,
                location=review.location,
                source_url=review.source_url,
                description_hash=hashlib.sha256(review.description.encode()).hexdigest(),
                discovered_at=now,
            )
            self._session.add(row)
            self._session.flush()
            self._session.add(
                JobDiscoverySnapshotRow(
                    job_id=row.id,
                    review_fingerprint=content_fingerprint,
                    review_json=review.model_dump(mode="json"),
                    created_at=now,
                )
            )
        application = self._session.scalar(
            select(ApplicationRow).where(
                ApplicationRow.workflow_id == workflow_id,
            )
        )
        outcome = "EXISTING"
        if application is None:
            outcome = "IMPORTED"
            application = ApplicationRow(
                id=str(uuid4()),
                workflow_id=workflow_id,
                profile_id=profile_id,
                job_id=row.id,
                state=WorkflowState.DEDUPLICATED.value,
                selected_document_version_id=None,
                created_at=now,
                updated_at=now,
            )
            self._session.add(application)
            self._session.add(
                WorkflowEventRow(
                    id=str(uuid4()),
                    workflow_id=workflow_id,
                    sequence=1,
                    prior_state=WorkflowState.DISCOVERED.value,
                    next_state=WorkflowState.DEDUPLICATED.value,
                    actor=f"{source}-discovery",
                    cause="User saved the exact public posting after review; "
                    "canonical identity checked. "
                    "Qualification not evaluated; no application opened or submitted.",
                    verification="NOT_REQUIRED",
                    retry_count=0,
                    occurred_at=now,
                )
            )
        elif application.job_id != row.id or application.profile_id != profile_id:
            raise GreenhouseImportConflictError("Local import identity conflicted")
        self._session.commit()
        job = JobRepository(self._session).get(row.id)
        workflow = WorkbenchRepository(self._session).get_snapshot(workflow_id)
        if job is None or workflow is None:
            raise GreenhouseImportConflictError("Local import result is unavailable")
        return GreenhouseImportResult.model_validate(
            {
                "outcome": outcome,
                "job": job,
                "workflow": workflow,
                "notice": SAVED_NOTICE,
            }
        )


class GreenhouseDiscoveryRepository(_ReviewedJobDiscoveryRepository):
    def import_reviewed(
        self, profile_id: str, review: GreenhouseJobReview
    ) -> GreenhouseImportResult:
        return self._save(
            profile_id,
            review,
            SOURCE,
            f"{review.board_token}:{review.posting_id}",
            review.review_fingerprint,
        )


class LinkedInDiscoveryRepository(_ReviewedJobDiscoveryRepository):
    def import_reviewed(
        self, profile_id: str, review: LinkedInSavedJobReview
    ) -> LinkedInImportResult:
        try:
            result = self._save(
                profile_id,
                review,
                LINKEDIN_SOURCE,
                review.external_id,
                review.content_fingerprint,
            )
        except GreenhouseImportConflictError as error:
            raise LinkedInImportConflictError(str(error)) from None
        application = (
            ApplicationRepository(self._session).get(result.workflow.application_id)
            if result.workflow is not None
            else None
        )
        return LinkedInImportResult.model_validate(
            {
                **result.model_dump(),
                "application": application,
                "notice": result.notice
                if result.outcome == "SOURCE_CHANGED"
                else (
                    "Reviewed LinkedIn source saved locally. Qualification has not been evaluated. "
                    "No candidate information sent and no application submitted."
                ),
            }
        )
