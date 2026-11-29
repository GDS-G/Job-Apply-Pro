"""App-lifetime bounded polling of explicitly granted exact steps only."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractContextManager, suppress
from datetime import UTC, datetime

from job_apply_pro.domain.recurring_workflows import latest_due_occurrence, require_aware
from job_apply_pro.domain.scheduled_steps import ScheduledStepCommand
from job_apply_pro.services.scheduled_step_polling import (
    PollingDisabledError,
    ScheduledStepPollingControl,
)
from job_apply_pro.services.scheduled_steps import ScheduledStepPreflightError, ScheduledStepService
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.scheduled_step_repository import ScheduledStepRepository


class ScheduledStepWorker:
    def __init__(
        self,
        repository: ScheduledStepRepository,
        service_factory: Callable[[], AbstractContextManager[ScheduledStepService]],
        control: ScheduledStepPollingControl,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.repository = repository
        self.service_factory = service_factory
        self.after_id: str | None = None
        self.control = control
        self.clock = clock

    def tick(self, now: datetime | None = None) -> None:
        status = self.control.status()
        if not status.enabled or not status.available:
            return
        if now is not None:
            now = require_aware(now)
        grants = self.repository.pending_page(self.after_id)
        self.after_id = str(grants[-1].request.id) if grants else None
        for grant in grants:
            current = self.control.status()
            if not current.enabled or current.revision != status.revision:
                return
            request = grant.request
            try:
                observed_at = require_aware(now or self.clock())
                if request.expires_at <= observed_at:
                    with suppress(LookupError, RecurringWorkflowConflictError):
                        self.repository.retire(
                            request.profile_id, request.id, grant.revision, "EXPIRED"
                        )
                    continue
                schedule = self.repository.get_schedule(request.profile_id, request.schedule_id)
                if (
                    schedule is None
                    or schedule.revision != request.schedule_revision
                    or latest_due_occurrence(schedule.policy, observed_at) is None
                ):
                    continue
                budget = self.repository.profile_budget(request.profile_id)
                if (
                    budget is None
                    or budget.revision != request.budget_revision
                    or budget.max_dispatches_per_utc_day == 0
                ):
                    continue
                with self.service_factory() as service:
                    service.run_due(
                        request.profile_id,
                        ScheduledStepCommand(grant_id=request.id, expected_revision=grant.revision),
                        now,
                        admission_gate=lambda operation: self.control.admit(
                            status.revision, operation
                        ),
                        on_finished=self.control.finished,
                    )
            except PollingDisabledError:
                return
            except ScheduledStepPreflightError as error:
                # Retire only a known nonexecuted stale/intervention preflight.
                # Atomic require_unconsumed prevents racing an in-flight effect.
                with suppress(LookupError, RecurringWorkflowConflictError):
                    self.repository.retire(
                        request.profile_id, request.id, grant.revision, error.reason
                    )
            except (LookupError, RecurringWorkflowConflictError):
                # Not due/changed budget/cap/competing admission has no side effect.
                # A consumed grant is excluded from every later page.
                continue
            except Exception:
                self.control.record_error(
                    "A scheduled step is unavailable; check the current browser and reports."
                )
                continue


async def run_scheduled_step_worker(
    worker: ScheduledStepWorker, stop: asyncio.Event, *, interval_seconds: float = 30
) -> None:
    if interval_seconds <= 0:
        raise ValueError("Polling interval must be positive")
    while not stop.is_set():
        try:
            await asyncio.to_thread(worker.tick)
        except Exception:
            # Uncertain admissions remain consumed; never bypass repository gates.
            # A construction/read failure has no authority to start another effect.
            worker.control.record_error(
                "Scheduled polling could not read its state; it will check again later."
            )
        with suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
