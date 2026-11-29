"""Read captured search context without starting a browser or changing state."""

from collections.abc import Callable

from sqlalchemy.orm import Session

from job_apply_pro.domain.browser import BrowserSessionSnapshot
from job_apply_pro.domain.portals import SupervisedPortalRunSnapshot
from job_apply_pro.domain.workbench import WorkflowRunSnapshot
from job_apply_pro.storage.repositories import BrowserRuntimeRepository, WorkbenchRepository
from job_apply_pro.storage.supervised_portal_repository import SupervisedPortalRepository


class SearchCaptureRepository:
    def __init__(self, session_factory: Callable[[], Session]):
        self._session_factory = session_factory

    def get_capture(
        self, run_id: str, session_id: str
    ) -> tuple[SupervisedPortalRunSnapshot, BrowserSessionSnapshot, WorkflowRunSnapshot]:
        with self._session_factory() as session:
            run = SupervisedPortalRepository(session).get(run_id)
            browser = BrowserRuntimeRepository(session).get_record(session_id)
            workflow = WorkbenchRepository(session).get_snapshot(run.workflow_id) if run else None
            if run is None or browser is None or workflow is None:
                raise LookupError("Captured search context not found")
            return run, browser, workflow
