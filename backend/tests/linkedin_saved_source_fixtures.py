"""Synthetic local capture and reviewer; never contacts a provider/browser."""

import hashlib
from datetime import timedelta
from uuid import uuid4

from sqlalchemy.orm import Session

from job_apply_pro.domain.job_discovery import LinkedInImportRequest
from job_apply_pro.domain.portals import (
    LinkedInJobPostingReview,
    SupervisedPortalRunSnapshot,
)
from job_apply_pro.domain.workbench import MockWorkflowCreate
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.job_discovery import LinkedInDiscoveryService
from job_apply_pro.services.workbench import WorkbenchService
from job_apply_pro.storage.job_discovery_repository import LinkedInDiscoveryRepository
from job_apply_pro.storage.models import BrowserSessionRow
from job_apply_pro.storage.repositories import (
    ApplicationRepository,
    CandidateRepository,
    JobRepository,
    WorkbenchRepository,
)
from job_apply_pro.storage.supervised_portal_repository import (
    SupervisedPortalRepository,
)


class CaptureFixture:
    def __init__(
        self,
        session: Session,
        profile_id: str,
        *,
        external_id: str = "987654321",
        workflow_id: str | None = None,
    ) -> None:
        self.session = session
        self.profile_id = profile_id
        if workflow_id is None:
            workflow = WorkbenchService(
                CandidateRepository(session),
                JobRepository(session),
                ApplicationRepository(session),
                WorkbenchRepository(session),
            ).start_mock_workflow(
                MockWorkflowCreate(
                    profile_id=profile_id,
                    employer="Capture fixture",
                    title="Captured page workspace",
                )
            )
            workflow_id = workflow.workflow_id
        self.run_id = str(uuid4())
        self.session_id = str(uuid4())
        self.page_hash = "a" * 32
        self.url = f"https://www.linkedin.com/jobs/view/{external_id}"
        self.run = SupervisedPortalRunSnapshot.model_validate(
            {
                "id": self.run_id,
                "portal": "LINKEDIN",
                "workflow_id": workflow_id,
                "browser_session_id": self.session_id,
                "state": "AWAITING_USER",
                "current_url": self.url,
                "allowed_origins": ["https://www.linkedin.com"],
                "page_fingerprint": self.page_hash,
                "current_match": {
                    "portal": "LINKEDIN",
                    "capability": "JOB_EXTRACTION",
                    "page_type": "JOB_DETAIL",
                    "confidence": 1.0,
                    "matched_signals": ["H1"],
                    "page_fingerprint": self.page_hash,
                    "requires_user_intervention": True,
                },
                "disposition": "USER_ACTION_REQUIRED",
                "intervention_reasons": ["USER_TAKEOVER"],
                "evidence": [],
                "created_at": utc_now(),
                "updated_at": utc_now(),
            }
        )
        self.session.add(
            BrowserSessionRow(
                id=self.session_id,
                workflow_id=workflow_id,
                engine="chromium",
                profile_name="synthetic",
                user_data_dir="synthetic/not-opened",
                artifact_dir="synthetic/not-opened",
                headless=True,
                state="USER_TAKEOVER",
                current_url=self.url,
                allowed_origins_json=["https://www.linkedin.com"],
                last_observation_json={
                    "url": self.url,
                    "page_fingerprint": self.page_hash,
                },
                trace_path=None,
                created_at=utc_now(),
                updated_at=utc_now(),
            )
        )
        self.session.commit()
        SupervisedPortalRepository(session).save(self.run)
        self.description = "Python is mandatory.\nDocker is preferred."
        self.observations = 0
        self.failure: Exception | None = None
        self.repository = LinkedInDiscoveryRepository(session)
        self.service = LinkedInDiscoveryService(self.repository, self)

    def get(self, run_id: str) -> SupervisedPortalRunSnapshot:
        assert run_id == self.run_id
        return self.run

    def review_linkedin_job_posting(self, run_id: str) -> LinkedInJobPostingReview:
        assert run_id == self.run_id
        self.observations += 1
        if self.failure is not None:
            raise self.failure
        return LinkedInJobPostingReview.model_validate(
            {
                "policy_version": "linkedin-job-posting-v1",
                "run_id": self.run_id,
                "browser_session_id": self.session_id,
                "source_url": self.url,
                "external_id": self.url.rsplit("/", 1)[-1],
                "title": "Synthetic Engineer",
                "employer": "Synthetic Employer",
                "location": "Remote",
                "description": self.description,
                "description_hash": hashlib.sha256(self.description.encode()).hexdigest(),
                "identity_review_fingerprint": f"{self.observations:064x}",
                "review_fingerprint": f"{self.observations + 100:064x}",
                "page_fingerprint": self.page_hash,
                "captured_at": utc_now() + timedelta(seconds=self.observations),
            }
        )

    def command(self) -> LinkedInImportRequest:
        review = self.service.preview_source(self.run_id)
        return LinkedInImportRequest(
            profile_id=self.profile_id,
            workflow_id=self.run.workflow_id,
            browser_session_id=self.session_id,
            page_fingerprint=self.page_hash,
            content_fingerprint=review.content_fingerprint,
        )
