from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from job_apply_pro.browser import worker_process as worker_module
from job_apply_pro.browser.worker_process import (
    BROWSER_LAUNCH_TIMEOUT_MS,
    BrowserStartupError,
    BrowserWorker,
)


def _data(tmp_path: Path) -> dict[str, Any]:
    return {
        "session_id": "synthetic-session",
        "workflow_id": "synthetic-workflow",
        "engine": "msedge",
        "profile_dir": str(tmp_path / "profile"),
        "artifact_dir": str(tmp_path / "artifacts"),
        "start_url": "http://127.0.0.1:8765/fixture",
        "current_url": "http://127.0.0.1:8765/fixture",
        "allowed_origins": ["http://127.0.0.1:8765"],
        "headless": True,
    }


def _receipt(tmp_path: Path) -> dict[str, Any]:
    value: dict[str, Any] = json.loads(
        (tmp_path / "artifacts" / "startup-diagnostics.json").read_text(encoding="utf-8")
    )
    return value


def test_worker_shutdown_does_not_start_playwright(monkeypatch: pytest.MonkeyPatch) -> None:
    factory = Mock()
    monkeypatch.setattr(worker_module, "sync_playwright", factory)
    worker = BrowserWorker()

    worker.close()

    factory.assert_not_called()


def test_initialization_failure_is_answered_and_receipt_contains_no_private_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    factory = Mock()
    factory.return_value.start.side_effect = OSError(
        "PRIVATE_TOKEN https://private.invalid/candidate C:/private-profile"
    )
    monkeypatch.setattr(worker_module, "sync_playwright", factory)
    request = {"id": "synthetic-request", "method": "start_session", "params": _data(tmp_path)}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(request) + "\n"))
    stdout = io.StringIO()
    monkeypatch.setattr(sys, "stdout", stdout)

    worker_module.main()

    response = json.loads(stdout.getvalue())
    assert response["id"] == "synthetic-request"
    assert response["error"] == {
        "type": "BrowserStartupError",
        "message": "BROWSER_STARTUP_OS_ERROR",
    }
    assert "PRIVATE_TOKEN" not in stdout.getvalue()
    assert "private.invalid" not in stdout.getvalue()
    assert "private-profile" not in stdout.getvalue()
    assert _receipt(tmp_path) == {
        "schema_version": 1,
        "phase": "PLAYWRIGHT_STARTING",
        "outcome": "FAILED",
        "error_code": "BROWSER_STARTUP_OS_ERROR",
    }
    saved = json.dumps(_receipt(tmp_path))
    assert "PRIVATE_TOKEN" not in saved
    assert "private.invalid" not in saved
    assert "private-profile" not in saved


def test_edge_launch_has_explicit_deadline_and_failure_phase(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    factory = Mock()
    playwright = factory.return_value.start.return_value
    timeout_error = PlaywrightTimeoutError("PRIVATE launch detail")
    playwright.chromium.launch_persistent_context.side_effect = timeout_error
    monkeypatch.setattr(worker_module, "sync_playwright", factory)
    worker = BrowserWorker()

    with pytest.raises(BrowserStartupError, match="BROWSER_STARTUP_TIMEOUT"):
        worker.start_session(_data(tmp_path))

    options = playwright.chromium.launch_persistent_context.call_args.kwargs
    assert options["channel"] == "msedge"
    assert options["timeout"] == BROWSER_LAUNCH_TIMEOUT_MS == 30_000
    assert _receipt(tmp_path) == {
        "schema_version": 1,
        "phase": "BROWSER_LAUNCHING",
        "outcome": "FAILED",
        "error_code": "BROWSER_STARTUP_TIMEOUT",
    }
    worker.close()
    playwright.stop.assert_called_once_with()


def test_successful_startup_records_active_only_after_observation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    factory = Mock()
    monkeypatch.setattr(worker_module, "sync_playwright", factory)
    playwright = factory.return_value.start.return_value
    context = playwright.chromium.launch_persistent_context.return_value
    context.pages = [Mock()]
    worker = BrowserWorker()
    monkeypatch.setattr(worker, "_attach_page", Mock())
    monkeypatch.setattr(worker, "_navigate", Mock())

    def observe(_session: object) -> Mock:
        assert _receipt(tmp_path)["phase"] == "OBSERVING"
        assert _receipt(tmp_path)["outcome"] == "STARTING"
        observation = Mock()
        observation.model_dump.return_value = {"synthetic": True}
        return observation

    monkeypatch.setattr(worker, "_observe", observe)
    result = worker.start_session(_data(tmp_path))

    assert result == {"synthetic": True}
    assert _receipt(tmp_path) == {
        "schema_version": 1,
        "phase": "COMPLETE",
        "outcome": "ACTIVE",
        "error_code": None,
    }
    worker.close()


def test_diagnostic_write_failure_does_not_mask_launch_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    factory = Mock()
    factory.return_value.start.side_effect = RuntimeError("original startup failure")
    monkeypatch.setattr(worker_module, "sync_playwright", factory)
    monkeypatch.setattr(Path, "write_text", Mock(side_effect=PermissionError("blocked")))

    with pytest.raises(BrowserStartupError, match="BROWSER_STARTUP_ERROR"):
        BrowserWorker().start_session(_data(tmp_path))
