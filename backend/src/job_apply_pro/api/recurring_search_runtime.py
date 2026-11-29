"""App-lifetime read-only search timer; starts no browser without standing authority."""

import asyncio
from contextlib import suppress

from job_apply_pro.api.routes.browser import get_browser_service
from job_apply_pro.api.routes.core import get_cipher
from job_apply_pro.config import get_settings
from job_apply_pro.domain.recurring_search import RecurringSearchGrant
from job_apply_pro.services.recurring_search import RecurringSearchService
from job_apply_pro.services.search_execution import RUNTIME_EPOCH
from job_apply_pro.services.supervised_portals import parse_portal_allowlist
from job_apply_pro.storage.database import SessionFactory
from job_apply_pro.storage.recurring_search_repository import RecurringSearchRepository


def recurring_search_available(grant: RecurringSearchGrant) -> bool:
    settings = get_settings()
    return (
        settings.automation_enabled
        and settings.supervised_portal_enabled
        and grant.scope.policy.policy.portal
        in parse_portal_allowlist(settings.supervised_portal_allowlist)
    )


class RecurringSearchWorker:
    def __init__(self) -> None:
        self.stopped = False
        self.last_error: str | None = None

    def stop(self) -> None:
        self.stopped = True

    def tick(self) -> None:
        if self.stopped:
            return
        with SessionFactory() as session:
            cipher = get_cipher()
            service = RecurringSearchService(
                RecurringSearchRepository(SessionFactory, cipher, RUNTIME_EPOCH),
                get_browser_service(session, cipher),
                enabled=lambda grant: not self.stopped and recurring_search_available(grant),
            )
            service.tick()


async def run_recurring_search_worker(
    worker: RecurringSearchWorker, stop: asyncio.Event, *, interval_seconds: float = 30
) -> None:
    if interval_seconds <= 0:
        raise ValueError("Polling interval must be positive")
    while not stop.is_set():
        try:
            await asyncio.to_thread(worker.tick)
        except Exception:
            worker.last_error = (
                "Recurring search state needs attention; inspect its plan and occurrence history."
            )
        with suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
    worker.stop()
