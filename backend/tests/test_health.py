import pytest
from fastapi.testclient import TestClient

from job_apply_pro.config import get_settings
from job_apply_pro.main import app


@pytest.mark.parametrize("environment", ["development", "isolated-integration-tests"])
def test_health_reports_current_build(monkeypatch: pytest.MonkeyPatch, environment: str) -> None:
    monkeypatch.setenv("JAP_ENVIRONMENT", environment)
    get_settings.cache_clear()
    response = TestClient(app).get("/api/v1/health")

    get_settings.cache_clear()
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "job-apply-pro-backend",
        "version": "0.84.0-alpha.1",
        "build": "Reviewed LinkedIn Saved Jobs and Readiness",
        "environment": environment,
    }


def test_dashboard_keeps_live_automation_disabled() -> None:
    response = TestClient(app).get("/api/v1/dashboard/summary")

    assert response.status_code == 200
    assert response.json()["automation_enabled"] is False
