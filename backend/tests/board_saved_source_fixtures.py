"""Synthetic source fixture using actual supervised assessment and local persistence."""

from datetime import timedelta
from unittest.mock import Mock

from sqlalchemy.orm import Session

from job_apply_pro.domain.board_discovery import BoardImportRequest, BoardSavedJobReview
from job_apply_pro.domain.browser import (
    BrowserEngine,
    BrowserSessionSnapshot,
    BrowserSessionState,
    BrowserStructuredJobPosting,
)
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.portals.catalog import PortalCatalog
from job_apply_pro.services.board_discovery import BoardDiscoveryService
from job_apply_pro.services.supervised_portals import (
    SupervisedBrowserProtocol,
    SupervisedPortalService,
)
from job_apply_pro.storage.board_discovery_repository import BoardDiscoveryRepository
from job_apply_pro.storage.models import BrowserSessionRow
from job_apply_pro.storage.supervised_portal_repository import SupervisedPortalRepository
from linkedin_saved_source_fixtures import CaptureFixture
from test_board_adapters import URLS, observation


class BoardCaptureFixture:
    def __init__(
        self, session: Session, profile_id: str, portal: PortalKind = PortalKind.INDEED
    ) -> None:
        base = CaptureFixture(session, profile_id)
        self.session, self.profile_id, self.portal = session, profile_id, portal
        self.run_id, self.session_id, self.page_hash = base.run_id, base.session_id, base.page_hash
        self.url = URLS[portal]
        self.page = observation(portal, page_fingerprint=self.page_hash)
        self.description = "Python is mandatory.\nDocker is preferred."
        self.run = base.run.model_copy(
            update={
                "portal": portal,
                "current_url": self.url,
                "allowed_origins": [self.page.origin],
                "current_match": None,
            }
        )
        SupervisedPortalRepository(session).save(self.run)
        self.browser = Mock(spec=SupervisedBrowserProtocol)
        self.browser.get_session.side_effect = lambda _: self.snapshot()
        self.browser.observe.side_effect = lambda _: self.capture()
        self.supervised = SupervisedPortalService(
            SupervisedPortalRepository(session),
            self.browser,
            PortalCatalog(),
            enabled=True,
            submission_enabled=False,
            allowed_portals=set(URLS),
        )
        self.repository = BoardDiscoveryRepository(session)
        self.service = BoardDiscoveryService(self.repository, self.supervised, base.service)
        self.capture()

    def snapshot(self) -> BrowserSessionSnapshot:
        return BrowserSessionSnapshot(
            id=self.session_id,
            workflow_id=self.run.workflow_id,
            engine=BrowserEngine.CHROMIUM,
            profile_name="synthetic",
            state=BrowserSessionState.USER_TAKEOVER,
            current_url=self.url,
            allowed_origins=[self.page.origin],
            observation=self.page,
            action_count=0,
            created_at=self.page.observed_at,
            updated_at=self.page.observed_at,
        )

    def capture(self) -> BrowserSessionSnapshot:
        from job_apply_pro.portals.board_adapters import BoardAdapter

        identity = BoardAdapter(self.portal).identify_job(self.url)
        self.page = self.page.model_copy(
            update={
                "structured_job_postings_complete": True,
                "structured_job_postings": [
                    BrowserStructuredJobPosting(
                        title="Software engineer",
                        employer="Example Corp",
                        location="Remote",
                        description=self.description,
                        source_url=self.url,
                        identifier=identity.external_id,
                    )
                ],
            }
        )
        row = self.session.get(BrowserSessionRow, self.session_id)
        assert row
        row.current_url = self.url
        row.allowed_origins_json = [self.page.origin]
        row.last_observation_json = self.page.model_dump(mode="json")
        self.session.commit()
        return self.snapshot()

    def preview(self) -> BoardSavedJobReview:
        source = self.service.preview_source(self.run_id)
        assert isinstance(source, BoardSavedJobReview)
        return source

    def command(self) -> BoardImportRequest:
        source = self.preview()
        return BoardImportRequest(
            profile_id=self.profile_id,
            workflow_id=self.run.workflow_id,
            browser_session_id=self.session_id,
            page_fingerprint=self.page_hash,
            content_fingerprint=source.content_fingerprint,
        )

    def later_capture(self) -> None:
        self.page = self.page.model_copy(
            update={"observed_at": self.page.observed_at + timedelta(seconds=1)}
        )
