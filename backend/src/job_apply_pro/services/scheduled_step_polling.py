"""Native-consented process-lifetime polling state and admission fencing."""

from collections.abc import Callable
from threading import RLock

from job_apply_pro.domain.scheduled_steps import (
    ScheduledStepPollingStatus,
    ScheduledStepPollingUpdate,
)
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError


class PollingDisabledError(RuntimeError):
    pass


class ScheduledStepPollingControl:
    def __init__(self, available: Callable[[], bool]) -> None:
        self._available = available
        self._lock = RLock()
        self._enabled = False
        self._revision = 1
        self._active = 0
        self._last_error: str | None = None

    def status(self) -> ScheduledStepPollingStatus:
        with self._lock:
            return ScheduledStepPollingStatus(
                enabled=self._enabled,
                revision=self._revision,
                available=self._available(),
                active_step_count=self._active,
                last_error=self._last_error,
            )

    def update(self, command: ScheduledStepPollingUpdate) -> ScheduledStepPollingStatus:
        with self._lock:
            if command.expected_revision != self._revision:
                raise RecurringWorkflowConflictError(
                    "Polling state changed; reload before confirming"
                )
            if command.enabled and not self._available():
                raise RecurringWorkflowConflictError("Supervised execution is unavailable")
            self._enabled = command.enabled
            self._revision += 1
            self._last_error = None
            return self.status()

    def stop(self) -> None:
        with self._lock:
            self._enabled = False
            self._revision += 1

    def record_error(self, message: str | None) -> None:
        with self._lock:
            self._last_error = message

    def admit[T](self, expected_revision: int, operation: Callable[[], T]) -> T:
        # Disable and admission serialize here. The lock covers only durable
        # admission, never a provider effect. Disable remains responsive in-flight.
        with self._lock:
            if not self._enabled or self._revision != expected_revision or not self._available():
                raise PollingDisabledError("Polling was disabled or changed")
            result = operation()
            self._active += 1
            return result

    def finished(self) -> None:
        with self._lock:
            self._active -= 1
            if self._active < 0:
                raise RuntimeError("Polling operation count is invalid")
