"""Construct scheduled application dependencies without starting browser work."""

from collections.abc import Generator
from contextlib import contextmanager

from job_apply_pro.api.routes.application_authority import get_authority_service
from job_apply_pro.api.routes.browser import get_browser_service
from job_apply_pro.api.routes.core import get_cipher
from job_apply_pro.api.routes.employer_handoff import get_employer_handoff_service
from job_apply_pro.api.routes.job_readiness import get_readiness_service
from job_apply_pro.api.routes.portals import get_portal_catalog, get_supervised_portal_service
from job_apply_pro.api.routes.scheduled_applications import get_service
from job_apply_pro.api.scheduled_step_runtime import polling_available
from job_apply_pro.services.scheduled_application_worker import ScheduledApplicationWorker
from job_apply_pro.services.scheduled_applications import ScheduledApplicationService
from job_apply_pro.storage.database import SessionFactory
from job_apply_pro.storage.scheduled_application_repository import ScheduledApplicationRepository


def create_scheduled_application_worker() -> ScheduledApplicationWorker:
    @contextmanager
    def service_factory() -> Generator[ScheduledApplicationService]:
        with SessionFactory() as session:
            cipher = get_cipher()
            browser = get_browser_service(session, cipher)
            readiness = get_readiness_service(session, cipher)
            supervised = get_supervised_portal_service(session, cipher, get_portal_catalog())
            employer = get_employer_handoff_service(session, cipher, readiness, browser, supervised)
            authority = get_authority_service(
                session, cipher, readiness, browser, supervised, employer
            )
            service = get_service(authority, session, cipher)
            service.enabled = lambda: not worker.stopped and polling_available()
            yield service

    worker = ScheduledApplicationWorker(
        ScheduledApplicationRepository(SessionFactory, get_cipher()),
        service_factory,
        available=polling_available,
    )
    return worker
