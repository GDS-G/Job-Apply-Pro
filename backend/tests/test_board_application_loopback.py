"""Real headless worker with HTTPS board URLs intercepted to loopback-only fixture bytes."""

from pathlib import Path
from unittest.mock import Mock
from urllib.request import urlopen
from uuid import uuid4

import pytest
from playwright.sync_api import Route, sync_playwright

from job_apply_pro.browser.native_board_launch import build_launch_action
from job_apply_pro.browser.operation_permits import RuntimeOperationPermits, RuntimeOperationScope
from job_apply_pro.browser.worker_process import BrowserWorker, WorkerSession
from job_apply_pro.domain.browser import BrowserSessionSnapshot
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.portals.board_adapters import BoardAdapter
from test_board_adapters import URLS
from test_native_application_runtime import native_page


@pytest.mark.parametrize("portal", list(URLS))
@pytest.mark.parametrize("mode", ["quick", "full"])
def test_real_headless_board_start_and_replay_block(
    tmp_path: Path, portal: PortalKind, mode: str
) -> None:
    label = (
        "Apply now"
        if portal is PortalKind.INDEED
        else "Quick Apply"
        if portal is PortalKind.ZIPRECRUITER
        else "Easy Apply"
    )
    if mode == "full":
        label = "Apply"
    body = f"""<h1>Software engineer</h1>
      <button type="button" onclick="start()">{label}</button>
      <script>let clicks=0; function start() {{ clicks++;
        document.body.innerHTML=`<h1>Application</h1>
          <label>Email<input type="email" required></label>
          <button type="button">Next</button>`; }}</script>"""
    worker = BrowserWorker()
    with native_page(body) as loopback, sync_playwright() as pw:
        profile, artifacts = tmp_path / "profile", tmp_path / "artifacts"
        artifacts.mkdir()
        context = pw.chromium.launch_persistent_context(str(profile), headless=True)
        try:
            # Every browser request is intercepted. No request reaches a provider.
            seen: list[str] = []

            def route(request: Route) -> None:
                seen.append(request.request.url)
                with urlopen(loopback, timeout=5) as response:
                    request.fulfill(status=200, content_type="text/html", body=response.read())

            context.route("**/*", route)
            page = context.pages[0]
            url = URLS[portal]
            page.goto(url)
            origin = "https://" + page.url.split("/")[2]
            session = WorkerSession(
                session_id="synthetic",
                workflow_id="application-workflow",
                engine="chromium",
                profile_dir=profile,
                artifact_dir=artifacts,
                start_url=url,
                current_url=url,
                allowed_origins={origin},
                headless=True,
                context=context,
                active_page=page,
            )
            worker._sessions[session.session_id] = session
            before = worker._observe(session)
            action = build_launch_action(before, BoardAdapter(portal).identify_job(url))
            key = next(c.control_key for c in before.controls if c.locator == action.locator)
            authority = Mock()
            authority.validate_runtime_operation.return_value = RuntimeOperationScope(
                operation_id=str(uuid4()),
                application_id="app",
                run_id="run",
                control_key=key,
                source_authority_fingerprint="a" * 64,
                purpose="APPLICATION_STARTED",
            )
            snapshot = BrowserSessionSnapshot(
                id=session.session_id,
                workflow_id=session.workflow_id,
                engine="chromium",
                profile_name="profile",
                state="ACTIVE",
                current_url=url,
                allowed_origins=[origin],
                observation=before,
                action_count=0,
                created_at=utc_now(),
                updated_at=utc_now(),
            )
            permits = RuntimeOperationPermits()
            permit = permits.issue(snapshot, action, authority)
            proof = permits.consume(permit, snapshot, action)
            result = worker.execute_permitted(
                session.session_id, action.model_dump(mode="json"), proof.model_dump(mode="json")
            )
            assert result["disposition"] == "CONFIRMED" and result["verified"] is True
            assert page.evaluate("clicks") == 1
            replay = worker.execute_permitted(
                session.session_id, action.model_dump(mode="json"), proof.model_dump(mode="json")
            )
            assert replay["disposition"] == "NOT_APPLIED"
            assert page.evaluate("clicks") == 1
            assert seen == [url]
        finally:
            context.close()
            worker._sessions.clear()
