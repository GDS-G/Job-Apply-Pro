"""Construct process-lifetime worker dependencies without opening a provider at startup."""

from collections.abc import Generator
from contextlib import contextmanager

from job_apply_pro.api.routes.browser import get_browser_service
from job_apply_pro.api.routes.core import get_cipher
from job_apply_pro.api.routes.job_readiness import (
    get_full_application_execution_service,
    get_greenhouse_application_service,
    get_readiness_service,
)
from job_apply_pro.api.routes.portals import (
    get_field_execution_service,
    get_portal_catalog,
    get_supervised_portal_service,
)
from job_apply_pro.config import get_settings
from job_apply_pro.services.scheduled_step_polling import ScheduledStepPollingControl
from job_apply_pro.services.scheduled_step_worker import ScheduledStepWorker
from job_apply_pro.services.scheduled_steps import ScheduledStepService
from job_apply_pro.storage.database import SessionFactory
from job_apply_pro.storage.scheduled_step_repository import ScheduledStepRepository


def polling_available() -> bool:
    settings = get_settings()
    return (
        settings.automation_enabled
        and settings.supervised_portal_enabled
        and settings.supervised_field_execution_enabled
        and bool(settings.supervised_portal_allowlist.strip())
    )


polling_control = ScheduledStepPollingControl(polling_available)


@contextmanager
def scheduled_service() -> Generator[ScheduledStepService]:
    with SessionFactory() as session:
        cipher = get_cipher()
        supervised = get_supervised_portal_service(session, cipher, get_portal_catalog())
        fields = get_field_execution_service(session, cipher)
        readiness = get_readiness_service(session, cipher)
        greenhouse = get_greenhouse_application_service(readiness, session, supervised)
        executor = get_full_application_execution_service(
            session,
            fields,
            greenhouse,
            supervised,
            readiness,
            get_browser_service(session, cipher),
            cipher,
        )
        yield ScheduledStepService(ScheduledStepRepository(SessionFactory), supervised, executor)


def create_scheduled_worker() -> ScheduledStepWorker:
    return ScheduledStepWorker(
        ScheduledStepRepository(SessionFactory), scheduled_service, polling_control
    )
