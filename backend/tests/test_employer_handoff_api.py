from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from job_apply_pro.api.routes.employer_handoff import get_employer_handoff_service
from job_apply_pro.config import get_settings
from job_apply_pro.main import create_app
from test_employer_handoff_service import service_fixture


def test_binding_routes_require_exact_native_approval_and_hide_internal_errors(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JAP_API_TOKEN", "employer-fixture-token")
    get_settings.cache_clear()
    service, _, admission, _, request = service_fixture(session)
    app = create_app()
    app.dependency_overrides[get_employer_handoff_service] = lambda: service
    client = TestClient(app, headers={"X-Job-Apply-Pro-Token": "employer-fixture-token"})
    root = "/api/v1/applications/app/employer-handoff"
    try:
        preview = client.post(root + f"/{admission.id}/binding-preview", json=request.model_dump())
        assert preview.status_code == 200
        binding = preview.json()
        endpoint = root + f"/bindings/{binding['id']}/approve"
        approval = {
            "expected_revision": binding["revision"],
            "expected_review_fingerprint": binding["review_fingerprint"],
        }
        assert client.post(endpoint, json=approval).status_code == 422
        approval["confirmation_phrase"] = "BIND REVIEWED EMPLOYER JOB"
        approved = client.post(endpoint, json=approval)
        assert approved.status_code == 200 and approved.json()["status"] == "ACTIVE"
        assert client.post(endpoint, json=approval).status_code == 409
        revoke = client.post(
            root + f"/bindings/{binding['id']}/revoke",
            json={"expected_revision": 2, "confirmation_phrase": "REVOKE EMPLOYER JOB BINDING"},
        )
        assert revoke.status_code == 200 and revoke.json()["status"] == "REVOKED"
        restored = client.get(root)
        assert restored.status_code == 200
        assert restored.json()["read_only"] is True
        assert restored.json()["bindings"][0]["revision"] == 3
        assert restored.json()["admissions"][0]["id"] == admission.id
        other = client.get("/api/v1/applications/other/employer-handoff")
        assert other.status_code == 200
        assert other.json()["admissions"] == [] and other.json()["bindings"] == []
        service.preview = Mock(side_effect=ValueError("private-url?secret=must-not-escape"))
        failure = client.post(
            root + "/preview",
            json={"run_id": "run", "control_key": "apply", "expected_page_fingerprint": "page"},
        )
        assert failure.status_code == 409
        assert "must-not-escape" not in failure.text
    finally:
        get_settings.cache_clear()
