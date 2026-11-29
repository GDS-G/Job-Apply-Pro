"""Exact new API contracts using a local router and synthetic capture."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from job_apply_pro.api.routes.portals import get_linkedin_discovery_service, router
from job_apply_pro.services.supervised_portals import SupervisedPortalPolicyError
from linkedin_saved_source_fixtures import CaptureFixture
from test_greenhouse_discovery_import import profile
from test_linkedin_saved_source import counts


def client(capture: CaptureFixture) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_linkedin_discovery_service] = lambda: capture.service
    return TestClient(app)


def test_preview_and_import_wire_contract_has_exact_job_application_workflow_binding(
    session: Session,
) -> None:
    capture = CaptureFixture(session, profile(session))
    path = f"/portals/supervised/runs/{capture.run_id}/linkedin"
    with client(capture) as http:
        preview = http.get(path + "/saved-source")
        assert preview.status_code == 200
        source = preview.json()
        assert source["source_kind"] == "linkedin-reviewed"
        assert source["capture"]["workflow_id"] == capture.run.workflow_id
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
        assert result["application"]["workflow_id"] == result["workflow"]["workflow_id"]
        assert result["application"]["profile_id"] == result["workflow"]["profile_id"]
        assert http.post(path + "/import", json=command).json()["outcome"] == "EXISTING"


@pytest.mark.parametrize("damage", ["extra_text", "short_page", "wrong_type"])
def test_malformed_import_body_is_422_and_zero_observation_or_write(
    session: Session, damage: str
) -> None:
    capture = CaptureFixture(session, profile(session))
    command = capture.command().model_dump()
    if damage == "extra_text":
        command["description"] = "Renderer text must not be accepted"
    elif damage == "short_page":
        command["page_fingerprint"] = "short"
    else:
        command["profile_id"] = 42
    before, observed = counts(session), capture.observations
    with client(capture) as http:
        result = http.post(
            f"/portals/supervised/runs/{capture.run_id}/linkedin/import", json=command
        )
    assert result.status_code == 422
    assert counts(session) == before and capture.observations == observed


def test_profile_mismatch_is_409_without_observation_or_write(session: Session) -> None:
    capture = CaptureFixture(session, profile(session))
    command = capture.command().model_dump()
    command["profile_id"] = profile(session, "Other selected profile")
    before, observed = counts(session), capture.observations
    with client(capture) as http:
        result = http.post(
            f"/portals/supervised/runs/{capture.run_id}/linkedin/import", json=command
        )
    assert result.status_code == 409
    assert counts(session) == before and capture.observations == observed


def test_existing_portal_policy_error_stays_403_and_zero_write(session: Session) -> None:
    capture = CaptureFixture(session, profile(session))
    command = capture.command().model_dump()
    capture.failure = SupervisedPortalPolicyError("Synthetic disabled/unsupported metadata")
    before = counts(session)
    with client(capture) as http:
        result = http.post(
            f"/portals/supervised/runs/{capture.run_id}/linkedin/import", json=command
        )
    assert result.status_code == 403 and counts(session) == before
