from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from job_apply_pro.api.routes.board_application import get_board_application_service, router
from test_board_application import LaunchFixture


def test_launch_api_derives_source_and_rejects_renderer_authority(
    session: Session, tmp_path: Path
) -> None:
    f = LaunchFixture(session, tmp_path)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_board_application_service] = lambda: f.service
    path = f"/applications/{f.ready.application_id}/board-launch"
    with TestClient(app) as client:
        preview = client.get(path)
        assert preview.status_code == 200 and preview.json()["phase"] == "OPEN"
        approval = {
            "expected_review_fingerprint": preview.json()["review_fingerprint"],
            "confirmation_phrase": "OPEN REVIEWED SAVED BOARD APPLICATION",
        }
        for extra in (
            {"start_url": "https://evil.example"},
            {"profile_name": "other"},
            {"run_id": "other"},
            {"allowed_origins": ["https://evil.example"]},
        ):
            assert client.post(path, json=approval | extra).status_code == 422
        assert (
            client.post(path, json=approval | {"expected_review_fingerprint": "0" * 64}).status_code
            == 409
        )
    f.supervised.stop.assert_not_called()


def test_launch_api_requires_authentication(monkeypatch: pytest.MonkeyPatch) -> None:
    from job_apply_pro.config import get_settings
    from job_apply_pro.main import create_app

    monkeypatch.setenv("JAP_API_TOKEN", "synthetic-board-launch-token")
    get_settings.cache_clear()
    service = Mock()
    app = create_app()
    app.dependency_overrides[get_board_application_service] = lambda: service
    try:
        with TestClient(app) as client:
            assert client.get("/api/v1/applications/app/board-launch").status_code == 401
            assert client.post("/api/v1/applications/app/board-launch", json={}).status_code == 401
        assert service.mock_calls == []
    finally:
        get_settings.cache_clear()
