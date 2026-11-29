from collections.abc import Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any

import pytest

from job_apply_pro.browser.opaque_targets import OpaqueTargetError
from job_apply_pro.browser.worker_process import BrowserStartupError, BrowserWorker
from job_apply_pro.domain.browser import BrowserObservation


@contextmanager
def server(state: dict[str, Any]) -> Generator[str]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            del format, args

        def do_GET(self) -> None:
            state.setdefault("paths", []).append(self.path)
            if state.get("redirect"):
                self.send_response(302)
                self.send_header("Location", state["redirect"])
                self.end_headers()
                return
            body = str(state.get("body", "<h1>Application</h1>")).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{http.server_port}"
    finally:
        http.shutdown()
        http.server_close()
        thread.join(timeout=5)


def begin(worker: BrowserWorker, tmp_path: Path, source_url: str) -> BrowserObservation:
    return BrowserObservation.model_validate(
        worker.start_session(
            dict(
                session_id="source",
                workflow_id="workflow",
                engine="chromium",
                headless=True,
                profile_dir=str(tmp_path / "source-profile"),
                artifact_dir=str(tmp_path / "source-artifact"),
                start_url=source_url,
                current_url=source_url,
                allowed_origins=[source_url],
            )
        )
    )


def admission(seen: BrowserObservation, tmp_path: Path) -> dict[str, Any]:
    target = seen.controls[0].observed_target
    assert target is not None
    return dict(
        session_id="target",
        workflow_id="workflow",
        engine="chromium",
        headless=True,
        profile_dir=str(tmp_path / "target-profile"),
        artifact_dir=str(tmp_path / "target-artifact"),
        source_session_id="source",
        source_sequence=seen.sequence,
        source_page_fingerprint=seen.page_fingerprint,
        target_reference=target.reference,
        approved_origin=target.origin,
    )


def test_private_target_exact_query_no_onclick_no_origin_expansion_and_no_recovery(
    tmp_path: Path,
) -> None:
    target_state: dict[str, Any] = {}
    source_state: dict[str, Any] = {}
    worker = BrowserWorker()
    try:
        with server(target_state) as target, server(source_state) as source:
            source_state["body"] = (
                f'<a href="{target}/apply?secret=fixture-123" '
                'onclick="throw new Error(1)">Apply</a>'
            )
            seen = begin(worker, tmp_path, source)
            opened = worker.start_target_session(admission(seen, tmp_path))
            assert "/apply?secret=fixture-123" in target_state["paths"]
            assert "fixture-123" not in str(opened)
            assert opened["url"] == target + "/apply"
            private = BrowserObservation.model_validate(opened).private_context
            assert private is not None
            worker._sessions["target"].active_page.evaluate(
                "() => localStorage.setItem('account-token', 'private-account-token')"
            )
            refreshed = BrowserObservation.model_validate(worker.observe("target"))
            assert refreshed.private_context is not None
            assert refreshed.private_context.browser_context_id == private.browser_context_id
            assert (
                refreshed.private_context.account_context_fingerprint
                != private.account_context_fingerprint
            )
            assert "private-account-token" not in refreshed.model_dump_json()
            worker._sessions["target"].active_page.evaluate(
                "() => history.replaceState({}, '', '?job=another-job')"
            )
            changed_url = BrowserObservation.model_validate(worker.observe("target"))
            assert changed_url.private_context is not None
            assert changed_url.url == refreshed.url
            assert (
                changed_url.private_context.current_url_fingerprint
                != refreshed.private_context.current_url_fingerprint
            )
            assert worker._sessions["source"].allowed_origins == {source}
            assert worker._sessions["target"].allowed_origins == {target}
            assert not list((tmp_path / "target-artifact").glob("trace*"))
            with pytest.raises(PermissionError, match="DESTINATION_BINDING_REQUIRED"):
                worker.execute("target", dict(kind="CLICK", intended_result="test"))
            with pytest.raises(PermissionError, match="FRESH_ADMISSION"):
                worker.restart_session("target")
    finally:
        worker.close()


def test_changed_raw_query_is_rejected_before_target_contact(tmp_path: Path) -> None:
    target_state: dict[str, Any] = {}
    source_state: dict[str, Any] = {}
    worker = BrowserWorker()
    try:
        with server(target_state) as target, server(source_state) as source:
            source_state["body"] = f'<a href="{target}/apply?job=1">Apply</a>'
            seen = begin(worker, tmp_path, source)
            worker._sessions["source"].active_page.locator("a").evaluate(
                "el => el.href = el.href.replace('job=1','job=2')"
            )
            with pytest.raises(OpaqueTargetError, match="NO_LONGER_MATCHES"):
                worker.start_target_session(admission(seen, tmp_path))
            assert not target_state.get("paths")
            assert "target" not in worker._sessions
    finally:
        worker.close()


def test_cross_origin_redirect_never_contacts_unapproved_server(tmp_path: Path) -> None:
    target_state: dict[str, Any] = {}
    other_state: dict[str, Any] = {}
    source_state: dict[str, Any] = {}
    worker = BrowserWorker()
    try:
        with (
            server(other_state) as other,
            server(target_state) as target,
            server(source_state) as source,
        ):
            source_state["body"] = f'<a href="{target}/apply?secret=fixture-456">Apply</a>'
            target_state["redirect"] = other + "/stolen?secret=fixture-456"
            seen = begin(worker, tmp_path, source)
            with pytest.raises(BrowserStartupError):
                worker.start_target_session(admission(seen, tmp_path))
            assert target_state.get("paths")
            assert not other_state.get("paths")
    finally:
        worker.close()


def test_private_navigation_and_later_observation_failures_never_expose_query(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    from job_apply_pro.browser.worker_process import WorkerSession, _response

    worker = BrowserWorker()
    source_state: dict[str, Any] = {}
    try:
        with server({}) as target, server(source_state) as source:
            source_state["body"] = f'<a href="{target}/apply?secret=private-goto-secret">Apply</a>'
            seen = begin(worker, tmp_path, source)

            def fail_goto(session: WorkerSession, url: str) -> None:
                raise RuntimeError("Navigation failed for " + url)

            monkeypatch.setattr(worker, "_navigate", fail_goto)
            with pytest.raises(BrowserStartupError) as failure:
                worker.start_target_session(admission(seen, tmp_path))
            assert "private-goto-secret" not in _response(1, error=failure.value)
            diagnostics = (tmp_path / "target-artifact" / "startup-diagnostics.json").read_text()
            assert "private-goto-secret" not in diagnostics
            assert json.loads(diagnostics)["error_code"] == "BROWSER_STARTUP_ERROR"

            def fail_observe(
                session: WorkerSession, *, publish_targets: bool = True
            ) -> BrowserObservation:
                raise RuntimeError("Observation failed " + session.current_url)

            monkeypatch.setattr(worker, "_observe", fail_observe)
            with pytest.raises(RuntimeError) as observed:
                worker.observe("target")
            assert "private-goto-secret" not in _response(2, error=observed.value)
    finally:
        worker.close()
