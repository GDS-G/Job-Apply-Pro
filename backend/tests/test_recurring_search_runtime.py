"""Lifecycle/capability tests are local and do not start a browser."""

import asyncio
from types import SimpleNamespace

import pytest

from job_apply_pro.api import recurring_search_runtime as runtime
from job_apply_pro.domain.recurring_search import RecurringSearchGrant
from job_apply_pro.services.recurring_search import RecurringSearchService
from test_recurring_search import configured as configured
from test_search_execution import Browser
from test_search_policy import repository as repository


def test_read_only_worker_requires_exact_provider_but_not_field_execution(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, _, grant = configured
    settings = SimpleNamespace(
        automation_enabled=True,
        supervised_portal_enabled=True,
        supervised_portal_allowlist="LINKEDIN",
        supervised_field_execution_enabled=False,
    )
    monkeypatch.setattr(runtime, "get_settings", lambda: settings)
    assert runtime.recurring_search_available(grant)
    settings.supervised_portal_allowlist = "INDEED"
    assert not runtime.recurring_search_available(grant)
    settings.supervised_portal_allowlist = "LINKEDIN"
    settings.automation_enabled = False
    assert not runtime.recurring_search_available(grant)
    settings.automation_enabled = True
    settings.supervised_portal_enabled = False
    assert not runtime.recurring_search_available(grant)


def test_stopped_worker_does_not_construct_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected() -> None:
        raise AssertionError("Stopped worker must not create a session")

    monkeypatch.setattr(runtime, "SessionFactory", unexpected)
    worker = runtime.RecurringSearchWorker()
    worker.stop()
    worker.tick()
    assert worker.stopped


def test_timer_is_serial_and_shutdown_fenced(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        worker = runtime.RecurringSearchWorker()
        stop = asyncio.Event()
        calls: list[str] = []

        def tick() -> None:
            calls.append("tick")
            stop.set()

        monkeypatch.setattr(worker, "tick", tick)
        await runtime.run_recurring_search_worker(worker, stop, interval_seconds=0.001)
        assert calls == ["tick"] and worker.stopped
        with pytest.raises(ValueError):
            await runtime.run_recurring_search_worker(worker, stop, interval_seconds=0)

    asyncio.run(run())


def test_timer_records_sanitized_failure_then_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        worker = runtime.RecurringSearchWorker()
        stop = asyncio.Event()

        def tick() -> None:
            stop.set()
            raise ValueError("secret fixture details must not escape")

        monkeypatch.setattr(worker, "tick", tick)
        await runtime.run_recurring_search_worker(worker, stop, interval_seconds=0.001)
        assert worker.last_error is not None and "secret" not in worker.last_error
        assert worker.stopped

    asyncio.run(run())
