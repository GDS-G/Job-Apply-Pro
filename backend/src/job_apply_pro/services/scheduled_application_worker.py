"""App-lifetime timer for separately approved single-use application continuations."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractContextManager, suppress
from datetime import datetime

from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.scheduled_applications import ScheduledApplicationService
from job_apply_pro.storage.application_authorization_repository import (
    ApplicationAuthorizationConflictError,
)
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.scheduled_application_repository import ScheduledApplicationRepository


class ScheduledApplicationWorker:
    def __init__(
        self,
        repository: ScheduledApplicationRepository,
        service_factory: Callable[[], AbstractContextManager[ScheduledApplicationService]],
        *,
        available: Callable[[], bool],
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.repository, self.service_factory = repository, service_factory
        self.available, self.clock = available, clock
        self.after_id: str | None = None
        self.last_error: str | None = None
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True

    def tick(self) -> None:
        if self.stopped or not self.available():
            return
        grants = self.repository.pending_page(self.after_id)
        self.after_id = str(grants[-1].id) if grants else None
        for grant in grants:
            if self.stopped or not self.available():
                return
            try:
                if grant.preview.occurrence.scheduled_at > self.clock():
                    continue
                with self.service_factory() as service:
                    service.run_due(grant)
            except (
                ValueError,
                LookupError,
                RecurringWorkflowConflictError,
                ApplicationAuthorizationConflictError,
            ):
                # Retire only a known unconsumed preflight. A completed, admitted,
                # uncertain or concurrently revoked grant can never be changed here.
                with suppress(LookupError, RecurringWorkflowConflictError):
                    self.repository.block_pending(grant, self.clock())
            except Exception:
                self.last_error = (
                    "A scheduled application needs attention; inspect its grant and receipts."
                )


async def run_scheduled_application_worker(
    worker: ScheduledApplicationWorker, stop: asyncio.Event, *, interval_seconds: float = 30
) -> None:
    if interval_seconds <= 0:
        raise ValueError("Polling interval must be positive")
    while not stop.is_set():
        try:
            await asyncio.to_thread(worker.tick)
        except Exception:
            worker.last_error = (
                "Scheduled application state could not be read; it will check again later."
            )
        with suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
    worker.stop()
