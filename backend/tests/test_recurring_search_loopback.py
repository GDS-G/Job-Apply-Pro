"""Real Chromium recurring search; every request fulfilled from loopback fixtures."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import Mock
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import uuid4

import pytest
from playwright.sync_api import Route

from job_apply_pro.browser.worker_process import BrowserWorker, WorkerSession
from job_apply_pro.domain.browser import BrowserSessionRecord
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.domain.recurring_search import RecurringSearchCommand
from job_apply_pro.portals.board_adapters import BoardAdapter
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.security.keys import StaticKeyProvider
from job_apply_pro.services.browser_runtime import BrowserRuntimeService
from job_apply_pro.services.recurring_search import RecurringSearchService
from job_apply_pro.services.search_execution import SearchExecutionService
from job_apply_pro.storage.recurring_search_repository import RecurringSearchRepository
from job_apply_pro.storage.repositories import BrowserRuntimeRepository
from job_apply_pro.storage.search_execution_repository import SearchExecutionRepository
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository
from test_board_adapters import URLS
from test_native_application_runtime import native_page
from test_recurring_search import Clock, approve
from test_search_execution import captured, opened
from test_search_policy import PROFILE, binding, policy
from test_search_policy import repository as repository


@pytest.mark.parametrize("portal", list(URLS))
def test_real_chromium_saved_search_runs_recurs_and_deduplicates_without_applications(
    repository: SearchPolicyRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    portal: PortalKind,
) -> None:
    Clock.current = datetime.now(UTC).replace(hour=10, minute=0, second=0, microsecond=0)
    for module in (
        "job_apply_pro.services.search_execution",
        "job_apply_pro.services.recurring_search",
        "job_apply_pro.storage.recurring_search_repository",
        "job_apply_pro.storage.search_execution_repository",
        "job_apply_pro.browser.worker_process",
    ):
        monkeypatch.setattr(module + ".datetime", Clock)
    origin = "https://" + str(urlsplit(URLS[portal]).hostname)
    search_url = origin + sorted(BoardAdapter(portal).spec.search_paths)[0]
    repository.save_binding(
        binding().model_copy(update={"portal": portal, "allowed_origins": (origin,)}), 0
    )
    repository.save_policy(
        policy().model_copy(update={"portal": portal, "saved_search_url": search_url}), 0
    )
    initial = SearchExecutionService(
        SearchExecutionRepository(
            repository._session_factory, SensitiveDataCipher(StaticKeyProvider(b"s" * 32)), "r" * 43
        ),
        Mock(),
    )
    data = tmp_path / "browser"
    profile = data / "chromium" / "existing"
    profile.mkdir(parents=True)
    session = repository._session_factory()
    browser_repository = BrowserRuntimeRepository(session)
    browser_repository.add(
        BrowserSessionRecord(
            id=str(uuid4()),
            workflow_id="old-fixture",
            engine="chromium",
            profile_name="existing",
            state="STOPPED",
            current_url=origin,
            allowed_origins=[origin],
            observation=None,
            action_count=0,
            created_at=Clock.current,
            updated_at=Clock.current,
            user_data_dir=str(profile),
            artifact_dir=str(tmp_path / "old-artifacts"),
            headless=False,
        )
    )
    posting = {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        "title": "Engineer",
        "hiringOrganization": {"@type": "Organization", "name": "Loopback"},
        "description": "Python",
        "url": URLS[portal],
    }
    body = (
        '<h1>Search jobs</h1><script type="application/ld+json">'
        + json.dumps(posting)
        + "</script>"
    )
    worker = BrowserWorker()
    launch = worker._launch

    # Only test harness rendering is headless. Production admission still validates
    # the real search proof and never grants generic/browser application actions.
    def headless_launch(params: dict[str, Any]) -> WorkerSession:
        return launch({**params, "headless": True})

    monkeypatch.setattr(worker, "_launch", headless_launch)
    seen: list[str] = []
    calls: list[str] = []
    transport = Mock()

    def call(method: str, params: dict[str, Any], **kwargs: Any) -> dict[str, object]:
        calls.append(method)
        if method == "start_search_session":
            return worker.start_search_session(params)
        if method == "observe":
            return worker.observe(params["session_id"])
        if method == "stop_session":
            return worker.stop_session(params["session_id"])
        raise AssertionError("Unexpected external mutation " + method)

    transport.call.side_effect = call
    workbench = Mock()
    workbench.get_snapshot.side_effect = AssertionError("No application may be fabricated")
    guard = Mock()
    guard.is_private_session.return_value = False
    runtime = BrowserRuntimeService(
        browser_repository,
        workbench,
        Mock(),
        initial.repository.cipher,
        transport,
        Mock(),
        browser_data_dir=data,
        browser_artifact_dir=tmp_path / "artifacts",
        automation_enabled=True,
        default_headless=False,
        employer_handoffs=guard,
    )
    with native_page(body) as local_url:

        def loopback_only(current: WorkerSession, route: Route) -> None:
            assert route.request.url == current.start_url
            assert route.request.method == "GET"
            seen.append(route.request.url)
            with urlopen(local_url, timeout=5) as response:
                route.fulfill(status=200, content_type="text/html", body=response.read())

        monkeypatch.setattr(worker, "_search_route", loopback_only)
        try:
            search = SearchExecutionService(initial.repository, runtime)
            result = captured(search, opened(search))
            assert result.state == "COMPLETED", result
            search.close(PROFILE, result.id)
            recurring = RecurringSearchService(
                RecurringSearchRepository(
                    repository._session_factory,
                    initial.repository.cipher,
                    initial.repository.runtime_epoch,
                ),
                runtime,
            )
            grant = recurring.preview(
                PROFILE,
                RecurringSearchCommand(
                    source_execution_id=result.id,
                    time_zone="UTC",
                    hour=11,
                    expires_at=Clock.current + timedelta(days=7),
                ),
            )
            approve(recurring, grant)
            Clock.current = Clock.current.replace(hour=11)
            first = recurring.tick()
            assert first[0].state == "COMPLETED", first
            assert first[0].listings[0].disposition == "NEW_ELIGIBLE"
            Clock.current += timedelta(days=1)
            second = recurring.tick()
            assert second[0].state == "COMPLETED", second
            assert second[0].listings[0].disposition == "DUPLICATE"
            assert len(seen) == 3
            assert calls.count("start_search_session") == 3
            assert set(calls) == {"start_search_session", "observe", "stop_session"}
            assert workbench.get_snapshot.call_count == 0
        finally:
            worker.close()
            session.close()
