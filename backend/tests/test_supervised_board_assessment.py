from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from job_apply_pro.api.routes.portals import get_supervised_portal_service
from job_apply_pro.config import get_settings
from job_apply_pro.domain.board_adapters import BoardDisposition, SupervisedBoardAssessment
from job_apply_pro.domain.browser import BrowserEngine, BrowserSessionSnapshot, BrowserSessionState
from job_apply_pro.domain.portals import (
    PortalKind,
    SupervisedPortalDisposition,
    SupervisedPortalRunSnapshot,
    SupervisedPortalRunState,
)
from job_apply_pro.main import create_app
from job_apply_pro.portals.catalog import PortalCatalog
from job_apply_pro.services.supervised_portals import (
    SupervisedBrowserProtocol,
    SupervisedPortalPolicyError,
    SupervisedPortalRepositoryProtocol,
    SupervisedPortalService,
    SupervisedPortalStateError,
)
from test_board_adapters import URLS, observation

RUN_ID = "11111111-1111-4111-8111-111111111111"
SESSION_ID = "22222222-2222-4222-8222-222222222222"


def setup_service(
    portal: PortalKind = PortalKind.LINKEDIN,
) -> tuple[SupervisedPortalService, Mock, Mock]:
    page = observation(portal)
    now = datetime(2026, 11, 5, tzinfo=UTC)
    run = SupervisedPortalRunSnapshot(
        id=RUN_ID,
        portal=portal,
        workflow_id="workflow-1",
        browser_session_id=SESSION_ID,
        state=SupervisedPortalRunState.AWAITING_USER,
        current_url=page.url,
        allowed_origins=[page.origin],
        page_fingerprint=page.page_fingerprint,
        disposition=SupervisedPortalDisposition.USER_ACTION_REQUIRED,
        intervention_reasons=[],
        evidence=[],
        created_at=now,
        updated_at=now,
    )
    session = BrowserSessionSnapshot(
        id=SESSION_ID,
        workflow_id=run.workflow_id,
        engine=BrowserEngine.CHROMIUM,
        profile_name="sanitized-fixture",
        state=BrowserSessionState.USER_TAKEOVER,
        current_url=page.url,
        allowed_origins=run.allowed_origins,
        observation=page,
        action_count=0,
        created_at=now,
        updated_at=now,
    )
    repository = Mock(spec=SupervisedPortalRepositoryProtocol)
    repository.get.return_value = run
    browser = Mock(spec=SupervisedBrowserProtocol)
    browser.get_session.return_value = session
    browser.observe.return_value = session
    service = SupervisedPortalService(
        repository,
        browser,
        PortalCatalog(),
        enabled=True,
        submission_enabled=False,
        allowed_portals=set(URLS),
    )
    return service, repository, browser


@pytest.mark.parametrize("portal", URLS)
def test_supervised_assessment_is_bound_fresh_and_read_only(portal: PortalKind) -> None:
    service, repository, browser = setup_service(portal)
    result = service.review_board_assessment(RUN_ID)
    assert result.run_id == RUN_ID and result.browser_session_id == SESSION_ID
    assert result.assessment.portal is portal
    assert result.assessment.disposition is BoardDisposition.READ_ONLY
    assert result.read_only
    assert len(result.review_fingerprint) == 64
    browser.observe.assert_called_once_with(SESSION_ID)
    for name in ["resume", "execute_action", "takeover", "stop", "stage_encrypted_upload"]:
        getattr(browser, name).assert_not_called()
    repository.save.assert_not_called()
    repository.add_evidence.assert_not_called()
    assert service.review_board_assessment(RUN_ID) == result


@pytest.mark.parametrize(
    "updates",
    [
        {"id": "different-session"},
        {"workflow_id": "different-workflow"},
        {"current_url": "https://www.linkedin.com/jobs/view/777"},
        {"allowed_origins": ["https://www.linkedin.com", "https://example.com"]},
        {"state": BrowserSessionState.ACTIVE},
        {"state": BrowserSessionState.STOPPED},
    ],
)
def test_foreign_or_uncaptured_session_rejected_before_observation(updates: dict[str, Any]) -> None:
    service, repository, browser = setup_service()
    browser.get_session.return_value = browser.get_session.return_value.model_copy(update=updates)
    with pytest.raises(SupervisedPortalStateError):
        service.review_board_assessment(RUN_ID)
    browser.observe.assert_not_called()
    repository.save.assert_not_called()


@pytest.mark.parametrize(
    "updates",
    [
        {"id": "different-session"},
        {"workflow_id": "different-workflow"},
        {"current_url": "https://www.linkedin.com/jobs/view/777"},
        {"allowed_origins": ["https://www.linkedin.com", "https://example.com"]},
        {"state": BrowserSessionState.ACTIVE},
        {"observation": None},
    ],
)
def test_session_change_during_observation_rejected(updates: dict[str, Any]) -> None:
    service, repository, browser = setup_service()
    browser.observe.return_value = browser.observe.return_value.model_copy(update=updates)
    with pytest.raises(SupervisedPortalStateError):
        service.review_board_assessment(RUN_ID)
    repository.save.assert_not_called()
    browser.execute_action.assert_not_called()


@pytest.mark.parametrize(
    "updates",
    [
        {"page_fingerprint": "changed"},
        {"url": "https://www.linkedin.com/jobs/view/777"},
        {"origin": "https://evil.example"},
    ],
)
def test_changed_observation_rejected(updates: dict[str, Any]) -> None:
    service, _, browser = setup_service()
    fresh = browser.observe.return_value
    browser.observe.return_value = fresh.model_copy(
        update={
            "observation": fresh.observation.model_copy(update=updates),
        }
    )
    with pytest.raises((SupervisedPortalStateError, SupervisedPortalPolicyError)):
        service.review_board_assessment(RUN_ID)


@pytest.mark.parametrize(
    "state",
    [
        SupervisedPortalRunState.STOPPED,
        SupervisedPortalRunState.SUBMISSION_CONFIRMED,
        SupervisedPortalRunState.SUBMISSION_UNCERTAIN,
    ],
)
def test_terminal_and_uncertain_runs_cannot_replan(state: SupervisedPortalRunState) -> None:
    service, repository, browser = setup_service()
    repository.get.return_value = repository.get.return_value.model_copy(update={"state": state})
    with pytest.raises(SupervisedPortalStateError):
        service.review_board_assessment(RUN_ID)
    browser.observe.assert_not_called()


def test_review_fingerprint_is_bound_to_run_and_session() -> None:
    service, repository, browser = setup_service()
    first = service.review_board_assessment(RUN_ID)
    repository.get.return_value = repository.get.return_value.model_copy(update={"id": "other-run"})
    second = service.review_board_assessment("other-run")
    assert first.assessment == second.assessment
    assert first.review_fingerprint != second.review_fingerprint
    assert browser.execute_action.call_count == 0


def test_disabled_policy_and_unsupported_portal_remain_blocked() -> None:
    _, repository, browser = setup_service()
    disabled = SupervisedPortalService(
        repository,
        browser,
        PortalCatalog(),
        enabled=False,
        submission_enabled=False,
        allowed_portals=set(URLS),
    )
    with pytest.raises(SupervisedPortalPolicyError):
        disabled.review_board_assessment(RUN_ID)
    run = repository.get.return_value.model_copy(update={"portal": PortalKind.WORKDAY})
    repository.get.return_value = run
    service = SupervisedPortalService(
        repository,
        browser,
        PortalCatalog(),
        enabled=True,
        submission_enabled=False,
        allowed_portals={PortalKind.WORKDAY},
    )
    with pytest.raises(SupervisedPortalPolicyError, match="No board adapter"):
        service.review_board_assessment(RUN_ID)


@pytest.fixture
def assessment_api(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, Mock]]:
    monkeypatch.setenv("JAP_API_TOKEN", "synthetic-board-assessment-token")
    get_settings.cache_clear()
    service = Mock(spec=SupervisedPortalService)
    app = create_app()
    app.dependency_overrides[get_supervised_portal_service] = lambda: service
    client = TestClient(app, headers={"X-Job-Apply-Pro-Token": "synthetic-board-assessment-token"})
    try:
        yield client, service
    finally:
        client.close()
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def test_board_assessment_api_returns_only_backend_review(
    assessment_api: tuple[TestClient, Mock],
) -> None:
    client, service = assessment_api
    real_service, _, _ = setup_service()
    review: SupervisedBoardAssessment = real_service.review_board_assessment(RUN_ID)
    service.review_board_assessment.return_value = review
    response = client.get(f"/api/v1/portals/supervised/runs/{RUN_ID}/board-assessment")
    assert response.status_code == 200
    assert response.json() == review.model_dump(mode="json")
    service.review_board_assessment.assert_called_once_with(RUN_ID)


@pytest.mark.parametrize(
    "error,code",
    [
        (LookupError("Missing run"), 404),
        (SupervisedPortalPolicyError("Disabled"), 403),
        (SupervisedPortalStateError("Changed page"), 409),
    ],
)
def test_board_assessment_api_maps_policy_and_stale_errors(
    assessment_api: tuple[TestClient, Mock],
    error: Exception,
    code: int,
) -> None:
    client, service = assessment_api
    service.review_board_assessment.side_effect = error
    response = client.get(f"/api/v1/portals/supervised/runs/{RUN_ID}/board-assessment")
    assert response.status_code == code


def test_board_assessment_api_requires_authentication(
    assessment_api: tuple[TestClient, Mock],
) -> None:
    client, service = assessment_api
    response = client.get(
        f"/api/v1/portals/supervised/runs/{RUN_ID}/board-assessment",
        headers={"X-Job-Apply-Pro-Token": "incorrect"},
    )
    assert response.status_code == 401
    service.review_board_assessment.assert_not_called()
