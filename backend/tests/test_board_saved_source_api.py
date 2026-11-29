import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from board_saved_source_fixtures import BoardCaptureFixture
from job_apply_pro.api.routes.portals import get_board_discovery_service, router
from job_apply_pro.domain.board_discovery import BOARD_SOURCE_BY_PORTAL
from job_apply_pro.domain.portals import PortalKind
from test_greenhouse_discovery_import import profile
from test_linkedin_saved_source import counts


def client(capture: BoardCaptureFixture) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_board_discovery_service] = lambda: capture.service
    return TestClient(app)


@pytest.mark.parametrize("portal", BOARD_SOURCE_BY_PORTAL)
def test_generic_board_source_preview_and_import_contract(
    session: Session, portal: PortalKind
) -> None:
    capture = BoardCaptureFixture(session, profile(session), portal)
    path = f"/portals/supervised/runs/{capture.run_id}/board"
    with client(capture) as http:
        preview = http.get(path + "/saved-source")
        assert preview.status_code == 200
        source = preview.json()
        assert source["source_kind"] == BOARD_SOURCE_BY_PORTAL[portal]
        assert source["portal"] == portal.value
        assert (
            source["capture"]["captured_at"] == capture.page.model_dump(mode="json")["observed_at"]
        )
        command = {
            "profile_id": capture.profile_id,
            "workflow_id": capture.run.workflow_id,
            "browser_session_id": capture.session_id,
            "page_fingerprint": capture.page_hash,
            "content_fingerprint": source["content_fingerprint"],
        }
        saved = http.post(path + "/import", json=command)
        assert saved.status_code == 200
        result = saved.json()
        assert result["outcome"] == "IMPORTED"
        assert result["job"]["id"] == result["application"]["job_id"]
        assert result["application"]["id"] == result["workflow"]["application_id"]
        assert http.post(path + "/import", json=command).json()["outcome"] == "EXISTING"


@pytest.mark.parametrize("damage", ["extra_content", "short_hash", "wrong_type"])
def test_generic_import_rejects_renderer_content_and_malformed_ids(
    session: Session, damage: str
) -> None:
    capture = BoardCaptureFixture(session, profile(session))
    command = capture.command().model_dump()
    if damage == "extra_content":
        command["description"] = "Do not trust renderer content"
    elif damage == "short_hash":
        command["page_fingerprint"] = "short"
    else:
        command["profile_id"] = 123
    before, reads = counts(session), capture.browser.observe.call_count
    with client(capture) as http:
        result = http.post(f"/portals/supervised/runs/{capture.run_id}/board/import", json=command)
    assert result.status_code == 422
    assert counts(session) == before and capture.browser.observe.call_count == reads


def test_generic_profile_mismatch_returns_conflict_before_observation(session: Session) -> None:
    capture = BoardCaptureFixture(session, profile(session))
    command = capture.command().model_dump()
    command["profile_id"] = profile(session, "Other")
    before, reads = counts(session), capture.browser.observe.call_count
    with client(capture) as http:
        result = http.post(f"/portals/supervised/runs/{capture.run_id}/board/import", json=command)
    assert result.status_code == 409
    assert counts(session) == before and capture.browser.observe.call_count == reads


def test_generic_source_api_preserves_worker_policy_failure(session: Session) -> None:
    from job_apply_pro.services.supervised_portals import SupervisedPortalPolicyError

    capture = BoardCaptureFixture(session, profile(session))
    command = capture.command().model_dump()
    capture.browser.observe.side_effect = SupervisedPortalPolicyError("Stopped by portal policy")
    before = counts(session)
    with client(capture) as http:
        result = http.post(f"/portals/supervised/runs/{capture.run_id}/board/import", json=command)
    assert result.status_code == 403 and counts(session) == before


def test_generic_source_endpoints_require_authentication(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import Mock

    from job_apply_pro.config import get_settings
    from job_apply_pro.main import create_app

    monkeypatch.setenv("JAP_API_TOKEN", "synthetic-board-source-token")
    get_settings.cache_clear()
    service = Mock()
    app = create_app()
    app.dependency_overrides[get_board_discovery_service] = lambda: service
    try:
        with TestClient(app) as http:
            root = "/api/v1/portals/supervised/runs/11111111-1111-4111-8111-111111111111/board"
            assert http.get(root + "/saved-source").status_code == 401
            assert http.post(root + "/import", json={}).status_code == 401
        assert service.mock_calls == []
    finally:
        get_settings.cache_clear()
