from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from job_apply_pro.api.routes.search_execution import (
    get_execution_repository,
    get_execution_service,
)
from job_apply_pro.browser.worker_process import BrowserWorker, WorkerSession
from job_apply_pro.config import get_settings
from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserActionKind,
    BrowserAuthorityContext,
    BrowserSessionCreate,
    BrowserSessionRecord,
    BrowserStructuredJobPosting,
)
from job_apply_pro.domain.search_execution import (
    SearchAccountApproval,
    SearchOpenCommand,
)
from job_apply_pro.domain.search_policy import SearchPolicyReference
from job_apply_pro.main import create_app
from job_apply_pro.services.browser_runtime import BrowserPolicyError, BrowserRuntimeService
from job_apply_pro.services.search_execution import SearchExecutionService
from job_apply_pro.storage.repositories import BrowserRuntimeRepository
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository
from test_board_adapters import observation
from test_search_execution import opened, setup
from test_search_policy import ORIGIN, PROFILE, policy
from test_search_policy import repository as repository


def test_real_runtime_opens_first_class_search_without_application_checkpoint(
    repository: SearchPolicyRepository, tmp_path: Path
) -> None:
    service, _ = setup(repository)
    data = tmp_path / "browser"
    profile_dir = data / "chromium" / "existing"
    profile_dir.mkdir(parents=True)
    session = repository._session_factory()
    browser_repository = BrowserRuntimeRepository(session)
    now = datetime.now(UTC)
    browser_repository.add(
        BrowserSessionRecord(
            id=str(uuid4()),
            workflow_id="previous-existing-profile",
            engine="chromium",
            profile_name="existing",
            state="STOPPED",
            current_url=ORIGIN,
            allowed_origins=[ORIGIN],
            observation=None,
            action_count=0,
            created_at=now,
            updated_at=now,
            user_data_dir=str(profile_dir),
            artifact_dir=str(tmp_path / "old-artifacts"),
            headless=False,
        )
    )
    workbench, checkpoints, worker = Mock(), Mock(), Mock()
    workbench.get_snapshot.side_effect = AssertionError(
        "Search must not require a fabricated application"
    )
    observed = None

    def call(method: str, params: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        nonlocal observed
        if method == "start_search_session":
            assert params["workflow_id"].startswith("saved-search:")
            assert params["search_scope"]["browser_session_id"] == params["session_id"]
            observed = observation(
                policy().portal,
                url=params["start_url"],
                observed_at=datetime.now(UTC),
                authority_context=BrowserAuthorityContext(
                    browser_context_id="a" * 43,
                    account_context_fingerprint="b" * 64,
                    current_url_fingerprint="c" * 64,
                ),
                structured_job_postings_complete=True,
                structured_job_postings=[
                    BrowserStructuredJobPosting(
                        title="Engineer",
                        employer="Fixture",
                        description="Python",
                        source_url=ORIGIN + "/jobs/view/123",
                    )
                ],
            )
            return observed.model_dump(mode="json")
        if method == "observe":
            assert observed is not None
            observed = observed.model_copy(
                update={"sequence": observed.sequence + 1, "observed_at": datetime.now(UTC)}
            )
            return observed.model_dump(mode="json")
        if method == "stop_session":
            return {"trace_path": None}
        raise AssertionError("Unexpected browser mutation: " + method)

    worker.call.side_effect = call
    guard = Mock()
    guard.is_private_session.return_value = False
    runtime = BrowserRuntimeService(
        browser_repository,
        workbench,
        checkpoints,
        service.repository.cipher,
        worker,
        Mock(),
        browser_data_dir=data,
        browser_artifact_dir=tmp_path / "artifacts",
        automation_enabled=True,
        default_headless=False,
        employer_handoffs=guard,
    )
    service = SearchExecutionService(service.repository, runtime)
    execution = opened(service)
    assert runtime.get_session(str(execution.scope.browser_session_id)).current_url.endswith(
        "keywords=Python%20Engineer"
    )
    review = service.preview_account(PROFILE, execution.id)
    assert review.account_review is not None
    result = service.capture(
        PROFILE,
        execution.id,
        SearchAccountApproval(
            expected_review_fingerprint=review.account_review.review_fingerprint,
            confirmation_phrase="CAPTURE REVIEWED SEARCH ACCOUNT",
        ),
    )
    assert result.state == "COMPLETED"
    action = BrowserAction(
        kind="NAVIGATE", intended_result="Synthetic attempt", url=ORIGIN + "/jobs/search?other=1"
    )
    with pytest.raises(BrowserPolicyError, match="capture-only"):
        runtime.execute_action(str(execution.scope.browser_session_id), action)
    with pytest.raises(BrowserPolicyError, match="fresh native review"):
        runtime.restart(str(execution.scope.browser_session_id))
    with pytest.raises(BrowserPolicyError, match="dedicated native admission"):
        runtime.create_session(
            BrowserSessionCreate(
                workflow_id=execution.scope.workflow_id, start_url=ORIGIN, profile_name="existing"
            )
        )
    service.close(PROFILE, execution.id)
    assert runtime.get_session(str(execution.scope.browser_session_id)).state == "STOPPED"
    workbench.get_snapshot.assert_not_called()
    guard.require_direct_scope.assert_not_called()
    assert not checkpoints.mock_calls
    session.close()


@pytest.mark.parametrize("kind", list(BrowserActionKind))
def test_worker_immutable_search_namespace_blocks_every_action_and_restart(
    tmp_path: Path, kind: BrowserActionKind, monkeypatch: pytest.MonkeyPatch
) -> None:
    worker = BrowserWorker()
    session = WorkerSession(
        session_id=str(uuid4()),
        workflow_id="saved-search:" + str(uuid4()),
        engine="chromium",
        profile_dir=tmp_path / "profile",
        artifact_dir=tmp_path / "artifacts",
        start_url=ORIGIN + "/jobs/search?q=x",
        current_url=ORIGIN + "/jobs/search?q=x",
        allowed_origins={ORIGIN},
        headless=False,
        context=Mock(),
        active_page=Mock(),
    )
    perform = Mock()
    monkeypatch.setattr(worker, "_perform", perform)
    action = BrowserAction(kind=kind, intended_result="Synthetic test")
    with pytest.raises(PermissionError, match="SEARCH_CAPTURE_ONLY"):
        worker._execute(session, action)
    with pytest.raises(PermissionError, match="SEARCH_REQUIRES_FRESH_REVIEW"):
        worker._restart_session(session)
    perform.assert_not_called()


def test_worker_search_start_proof_and_navigation_redirect_guard(
    repository: SearchPolicyRepository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, _ = setup(repository)
    preview = service.preview_open(
        PROFILE,
        SearchOpenCommand(reference=SearchPolicyReference(policy_id=policy().id, revision=1)),
    )
    scope = preview.scope
    data = {
        "session_id": str(scope.browser_session_id),
        "workflow_id": scope.workflow_id,
        "engine": "chromium",
        "profile_dir": str(tmp_path / "existing"),
        "artifact_dir": str(tmp_path / "artifacts"),
        "start_url": scope.policy.policy.saved_search_url,
        "current_url": scope.policy.policy.saved_search_url,
        "allowed_origins": [ORIGIN],
        "headless": False,
        "search_scope": scope.model_dump(mode="json"),
    }
    worker = BrowserWorker()
    monkeypatch.setattr(worker, "_start_session", Mock(return_value={"fixture": True}))
    with pytest.raises(PermissionError, match="SEARCH_ADMISSION_REQUIRED"):
        worker.start_session(data)
    assert worker.start_search_session(data) == {"fixture": True}
    for key, value in (
        ("workflow_id", "other"),
        ("current_url", ORIGIN + "/jobs/search?q=different"),
        ("allowed_origins", [ORIGIN, "https://evil.test"]),
        ("session_id", str(uuid4())),
        ("headless", True),
    ):
        with pytest.raises(PermissionError, match="SEARCH_ADMISSION_REQUIRED"):
            worker.start_search_session({**data, key: value})
    session = Mock(start_url=data["start_url"])
    route = Mock()
    route.request.is_navigation_request.return_value = True
    route.request.method = "GET"
    route.request.url = ORIGIN + "/jobs/search?q=unreviewed"
    worker._search_route(session, route)
    route.abort.assert_called_once_with("blockedbyclient")
    route.fetch.assert_not_called()
    route.reset_mock()
    route.request.url = data["start_url"]
    route.fetch.return_value.status = 302
    route.fetch.return_value.headers = {"location": "https://evil.test/collect"}
    worker._search_route(session, route)
    route.abort.assert_called_once_with("blockedbyclient")
    route.fulfill.assert_not_called()


def test_search_routes_require_auth_and_strict_approvals(
    repository: SearchPolicyRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, browser = setup(repository)
    monkeypatch.setenv("JAP_API_TOKEN", "synthetic-test-token")
    get_settings.cache_clear()
    app = create_app()
    app.dependency_overrides[get_execution_service] = lambda: service
    app.dependency_overrides[get_execution_repository] = lambda: service.repository
    client = TestClient(app, headers={"X-Job-Apply-Pro-Token": "synthetic-test-token"})
    url = f"/api/v1/search/profiles/{PROFILE}/executions"
    assert client.get(url, headers={"X-Job-Apply-Pro-Token": "wrong"}).status_code == 401
    response = client.post(
        url + "/preview", json={"reference": {"policy_id": str(policy().id), "revision": 1}}
    )
    assert response.status_code == 200, response.text
    preview = response.json()
    approval = {
        "expected_review_fingerprint": preview["open_review_fingerprint"],
        "confirmation_phrase": "OPEN EXACT SAVED SEARCH",
    }
    assert (
        client.post(
            url + f"/{preview['id']}/open", json={**approval, "already_approved": True}
        ).status_code
        == 422
    )
    assert browser.opens == 0
    assert client.post(url + f"/{preview['id']}/open", json=approval).status_code == 200
    assert browser.opens == 1
    before = browser.observes
    service.repository.runtime_epoch = "n" * 43
    listed = client.get(url).json()
    assert listed[0]["state"] == "HELD"
    assert browser.observes == before
    get_settings.cache_clear()


def test_search_structured_capture_budget_is_separate_from_application_default() -> None:
    import json

    from job_apply_pro.browser.structured_jobs import parse_structured_job_postings

    items = [
        {
            "@type": "JobPosting",
            "title": "Engineer",
            "hiringOrganization": {"name": "Synthetic"},
            "description": "Python",
            "url": ORIGIN + f"/jobs/view/{i + 1}",
        }
        for i in range(20)
    ]
    source = json.dumps(items)
    assert parse_structured_job_postings([source], complete=True) == ([], False)
    records, complete = parse_structured_job_postings([source], complete=True, max_records=100)
    assert len(records) == 20 and complete
    assert parse_structured_job_postings([source], complete=True, max_records=101) == ([], False)
    assert parse_structured_job_postings([source] * 6, complete=True, max_records=100) == (
        [],
        False,
    )


def test_real_headless_worker_captures_local_search_fixture_with_exact_query(
    tmp_path: Path,
) -> None:
    """Only loopback HTTP and a disposable profile. No provider or user account request."""
    import json
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    from job_apply_pro.domain.browser import BrowserObservation

    postings = [
        {
            "@type": "JobPosting",
            "title": f"Engineer {i}",
            "hiringOrganization": {"name": "Synthetic"},
            "description": "Python systems",
            "url": ORIGIN + f"/jobs/view/{i + 1}",
        }
        for i in range(20)
    ]
    html = (
        '<html><title>Local search fixture</title><h1>Job search</h1><a href="?page=2">Next</a>'
        '<script type="application/ld+json">' + json.dumps(postings) + "</script></html>"
    ).encode()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    url = origin + "/search?keywords=Python%20Engineer"
    worker = BrowserWorker()
    session_id = str(uuid4())
    try:
        # Private fixture startup bypasses only the public HTTPS provider proof.
        # The actual immutable search scope, page routing and capture code run.
        result = worker._start_session(
            {
                "session_id": session_id,
                "workflow_id": "saved-search:" + str(uuid4()),
                "engine": "chromium",
                "profile_dir": str(tmp_path / "fixture-profile"),
                "artifact_dir": str(tmp_path / "artifacts"),
                "start_url": url,
                "current_url": url,
                "allowed_origins": [origin],
                "headless": True,
            }
        )
        captured = BrowserObservation.model_validate(result)
        assert captured.url == url and captured.structured_job_postings_complete
        assert len(captured.structured_job_postings) == 20
        assert captured.authority_context and captured.authority_context.current_url_fingerprint
        assert all(control.observed_target is None for control in captured.controls)
        next_link = next(c for c in captured.controls if c.text == "Next")
        assert next_link.href_has_query and "page=2" not in next_link.resolved_href
        with pytest.raises(PermissionError, match="SEARCH_CAPTURE_ONLY"):
            worker.execute(
                session_id,
                BrowserAction(
                    kind="NAVIGATE", intended_result="Fixture denied", url=origin + "/search?page=2"
                ).model_dump(mode="json"),
            )
    finally:
        worker.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
