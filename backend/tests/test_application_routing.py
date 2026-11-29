from datetime import UTC, datetime
from unittest.mock import Mock
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from job_apply_pro.api.routes.portals import get_supervised_portal_service
from job_apply_pro.config import get_settings
from job_apply_pro.domain.application_routing import ApplicationRouteMode, FullApplicationAction
from job_apply_pro.domain.browser import (
    BrowserObservation,
    BrowserObservedControl,
    BrowserSessionState,
)
from job_apply_pro.domain.portals import (
    PortalKind,
    SupervisedPortalDisposition,
    SupervisedPortalLinkNavigationReview,
    SupervisedPortalRunSnapshot,
    SupervisedPortalRunState,
)
from job_apply_pro.main import create_app
from job_apply_pro.portals.application_routing import (
    ApplicationRoutingError,
    application_url,
    portal_for_url,
    resolve_application_route,
)
from job_apply_pro.portals.catalog import PortalCatalog
from job_apply_pro.services.full_application import FullApplicationService
from job_apply_pro.services.greenhouse_form import GreenhouseFormContractService
from job_apply_pro.services.supervised_portals import (
    SupervisedPortalService,
    SupervisedPortalStateError,
)


def observation(
    url: str = "https://www.linkedin.com/jobs/view/123",
    *,
    page_type: str = "JOB_DETAIL",
    controls: list[dict[str, object]] | None = None,
) -> BrowserObservation:
    return BrowserObservation(
        sequence=1,
        url=url,
        title="Fixture",
        origin=f"https://{urlsplit(url).hostname}",
        page_type=page_type,
        page_fingerprint="fixture-page-1",
        tabs=[],
        accessibility_snapshot="",
        visible_text="Sanitized fixture",
        controls=[BrowserObservedControl.model_validate(value) for value in controls or []],
        validation_errors=[],
        modals=[],
        console_errors=[],
        network_failures=[],
        upload_status=[],
        download_status=[],
        screenshot_path="fixture.png",
        observed_at=datetime.now(UTC),
    )


def link(
    target: str = "https://job-boards.greenhouse.io/acme/jobs/123", /, **updates: object
) -> dict[str, object]:
    return {
        "index": 0,
        "control_key": "apply",
        "tag": "a",
        "label": "Apply on company website",
        "href": target,
        "visible": True,
        **updates,
    }


def field(**updates: object) -> dict[str, object]:
    return {
        "index": 1,
        "control_key": "first",
        "tag": "input",
        "type": "text",
        "label": "First name",
        "visible": True,
        "required": True,
        **updates,
    }


def next_button(**updates: object) -> dict[str, object]:
    return {
        "index": 2,
        "control_key": "next",
        "tag": "button",
        "type": "button",
        "label": "Continue",
        "visible": True,
        **updates,
    }


@pytest.mark.parametrize(
    ("host", "portal"),
    [
        ("linkedin.com", PortalKind.LINKEDIN),
        ("www.indeed.com", PortalKind.INDEED),
        ("dice.com", PortalKind.DICE),
        ("glassdoor.com", PortalKind.GLASSDOOR),
        ("careerbuilder.com", PortalKind.CAREERBUILDER),
        ("monster.com", PortalKind.MONSTER),
        ("ziprecruiter.com", PortalKind.ZIPRECRUITER),
        ("job-boards.greenhouse.io", PortalKind.GREENHOUSE),
        ("boards.greenhouse.io", PortalKind.GREENHOUSE),
        ("acme.wd5.myworkdayjobs.com", PortalKind.WORKDAY),
        ("acme.taleo.net", PortalKind.TALEO),
        ("careers.acme.example", PortalKind.COMPANY_CAREERS),
        ("linkedin.com.attacker.example", PortalKind.COMPANY_CAREERS),
    ],
)
def test_classifies_all_configured_hosts(host: str, portal: PortalKind) -> None:
    assert portal_for_url(f"https://{host}/jobs/123") is portal


def test_routes_exact_employer_handoff_without_granting_permission() -> None:
    current = observation(controls=[link()])
    route = resolve_application_route(
        PortalKind.LINKEDIN, current, "apply", approved_origins=[current.origin]
    )
    assert route.target_portal is PortalKind.GREENHOUSE
    assert route.application_mode is ApplicationRouteMode.FULL_APPLICATION
    assert route.target_url == "https://job-boards.greenhouse.io/acme/jobs/123"
    assert route.requires_origin_approval
    assert not route.navigation_authorized
    assert any("readiness" in item for item in route.missing_requirements)
    assert (
        route.route_fingerprint
        != resolve_application_route(
            PortalKind.LINKEDIN, current, "apply", approved_origins=[route.target_origin]
        ).route_fingerprint
    )


@pytest.mark.parametrize(
    "target",
    [
        "https://boards.greenhouse.io/acme/jobs/123?gh_src=tracking",
        "https://boards.greenhouse.io/acme/jobs/123#application",
        "https://user:secret@boards.greenhouse.io/acme/jobs/123",
        "http://careers.example.com/jobs/123",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "https://127.0.0.1/jobs",
        "https://localhost/jobs",
        "https://app.internal/jobs",
        "https://careers.example.com:8443/jobs",
    ],
)
def test_rejects_redacted_or_unsafe_targets(target: str) -> None:
    with pytest.raises(ApplicationRoutingError):
        resolve_application_route(
            PortalKind.LINKEDIN, observation(controls=[link(target)]), "apply"
        )


@pytest.mark.parametrize(
    "updates",
    [
        {"visible": False},
        {"disabled": True},
        {"busy": True},
        {"inert": True},
        {"accessibility_hidden": True},
        {"legal_attestation": True},
        {"repeat_count": 2},
        {"href_download": True},
        {"label": "Submit application"},
        {"label": "Save job"},
        {"tag": "button"},
        {"resolved_href": "https://different.example.com/jobs"},
    ],
)
def test_rejects_unsafe_or_ambiguous_launch_controls(updates: dict[str, object]) -> None:
    with pytest.raises(ApplicationRoutingError):
        resolve_application_route(
            PortalKind.LINKEDIN, observation(controls=[link(**updates)]), "apply"
        )


def test_rejects_duplicate_control_and_stale_source_identity() -> None:
    with pytest.raises(ApplicationRoutingError):
        resolve_application_route(
            PortalKind.LINKEDIN, observation(controls=[link(), link()]), "apply"
        )
    with pytest.raises(ApplicationRoutingError):
        resolve_application_route(PortalKind.DICE, observation(controls=[link()]), "apply")


def test_resolves_relative_same_board_link_without_guessing() -> None:
    current = observation(controls=[link("/jobs/view/123/application")])
    route = resolve_application_route(
        PortalKind.LINKEDIN, current, "apply", approved_origins=[current.origin]
    )
    assert route.application_mode is ApplicationRouteMode.BOARD_HOSTED
    assert not route.requires_origin_approval
    assert not route.navigation_authorized


@pytest.mark.parametrize(
    "url", ["https://careers.example.com/\\jobs", "https://careers.example.com/jobs\n"]
)
def test_rejects_ambiguous_url_syntax(url: str) -> None:
    with pytest.raises(ApplicationRoutingError):
        application_url(url)


@pytest.mark.parametrize(
    ("portal", "host"),
    [
        (PortalKind.WORKDAY, "acme.myworkdayjobs.com"),
        (PortalKind.TALEO, "acme.taleo.net"),
        (PortalKind.COMPANY_CAREERS, "careers.acme.example"),
        (PortalKind.LINKEDIN, "www.linkedin.com"),
        (PortalKind.INDEED, "www.indeed.com"),
        (PortalKind.DICE, "www.dice.com"),
    ],
)
def test_full_form_plans_pending_fields_for_portals(portal: PortalKind, host: str) -> None:
    current = observation(
        f"https://{host}/apply", page_type="APPLICATION_FORM", controls=[field(), next_button()]
    )
    plan = FullApplicationService().assess(portal, current, approved_origins=[current.origin])
    assert plan.supported
    assert plan.required_control_count == 1
    assert plan.controls[0].action is FullApplicationAction.REVIEW_FIELD
    assert not plan.ready_to_advance
    assert not plan.execution_authorized


def test_full_form_native_validity_allows_reviewed_next_only() -> None:
    current = observation(
        "https://careers.acme.example/apply",
        page_type="APPLICATION_FORM",
        controls=[field(will_validate=True, constraint_satisfied=True), next_button()],
    )
    plan = FullApplicationService().assess(
        PortalKind.COMPANY_CAREERS, current, approved_origins=[current.origin]
    )
    assert plan.ready_to_advance
    assert plan.navigation_control_key == "next"
    assert not plan.execution_authorized
    errors = current.model_copy(update={"validation_errors": ["Invalid answer"]})
    assert (
        not FullApplicationService()
        .assess(PortalKind.COMPANY_CAREERS, errors, approved_origins=[current.origin])
        .ready_to_advance
    )


@pytest.mark.parametrize(
    "updates",
    [
        {"legal_attestation": True},
        {"visible": False},
        {"repeat_count": 2},
        {"disabled": True},
        {"read_only": True},
        {"tag": "div", "role": "combobox"},
    ],
)
def test_full_form_holds_unresolved_sensitive_or_unsupported_controls(
    updates: dict[str, object],
) -> None:
    current = observation(
        "https://careers.acme.example/apply",
        page_type="APPLICATION_FORM",
        controls=[field(**updates), next_button()],
    )
    plan = FullApplicationService().assess(
        PortalKind.COMPANY_CAREERS, current, approved_origins=[current.origin]
    )
    assert not plan.ready_to_advance
    assert plan.controls[0].action is FullApplicationAction.USER_INTERVENTION


@pytest.mark.parametrize(
    "stage", ["LOGIN", "MFA", "CAPTCHA", "ASSESSMENT", "UNKNOWN", "CONFIRMATION"]
)
def test_full_form_does_not_guess_challenges_or_confirmation(stage: str) -> None:
    current = observation(
        "https://careers.acme.example/apply", page_type=stage, controls=[next_button()]
    )
    plan = FullApplicationService().assess(
        PortalKind.COMPANY_CAREERS, current, approved_origins=[current.origin]
    )
    assert not plan.supported
    assert not plan.ready_to_advance
    assert not plan.controls


def test_full_form_requires_exact_origin_and_reuses_greenhouse() -> None:
    current = observation(
        "https://job-boards.greenhouse.io/acme/jobs/123",
        page_type="APPLICATION_FORM",
        controls=[field(), next_button()],
    )
    with pytest.raises(ApplicationRoutingError):
        FullApplicationService().assess(PortalKind.GREENHOUSE, current, approved_origins=[])
    plan = FullApplicationService().assess(
        PortalKind.GREENHOUSE, current, approved_origins=[current.origin]
    )
    assert plan.greenhouse_form == GreenhouseFormContractService().assess(current)
    assert plan.controls[0].action is FullApplicationAction.REVIEW_FIELD
    assert not plan.execution_authorized


def test_full_form_upload_and_final_submission_remain_separate_gates() -> None:
    current = observation(
        "https://careers.acme.example/apply",
        page_type="SUBMISSION_REVIEW",
        controls=[
            field(type="file", label="Resume"),
            next_button(label="Submit application"),
        ],
    )
    plan = FullApplicationService().assess(
        PortalKind.COMPANY_CAREERS, current, approved_origins=[current.origin]
    )
    assert plan.controls[0].action is FullApplicationAction.REVIEW_DOCUMENT_UPLOAD
    assert plan.final_submission_control_key == "next"
    assert not plan.ready_to_advance


def service_fixture(current: BrowserObservation) -> tuple[SupervisedPortalService, Mock, Mock]:
    now = datetime.now(UTC)
    run = SupervisedPortalRunSnapshot(
        id="run",
        portal=portal_for_url(current.url),
        workflow_id="workflow",
        browser_session_id="session",
        state=SupervisedPortalRunState.AWAITING_USER,
        current_url=current.url,
        allowed_origins=[current.origin],
        page_fingerprint=current.page_fingerprint,
        disposition=SupervisedPortalDisposition.USER_ACTION_REQUIRED,
        intervention_reasons=[],
        evidence=[],
        created_at=now,
        updated_at=now,
    )
    repository = Mock()
    repository.get.return_value = run
    browser = Mock()
    browser.get_session.return_value = Mock(
        state=BrowserSessionState.USER_TAKEOVER, observation=current
    )
    browser.observe.return_value = Mock(observation=current)
    service = SupervisedPortalService(
        repository,
        browser,
        PortalCatalog(),
        enabled=True,
        submission_enabled=False,
        allowed_portals=set(PortalKind),
    )
    return service, repository, browser


def test_service_preview_is_read_only_and_preserves_origin_boundary() -> None:
    current = observation(controls=[link()])
    service, repository, browser = service_fixture(current)
    route = service.preview_application_route(
        "run",
        "apply",
        SupervisedPortalLinkNavigationReview(expected_page_fingerprint=current.page_fingerprint),
    )
    assert route.target_portal is PortalKind.GREENHOUSE
    browser.execute_action.assert_not_called()
    browser.resume.assert_not_called()
    browser.create_session.assert_not_called()
    repository.save.assert_not_called()
    assert repository.get.return_value.allowed_origins == [current.origin]


@pytest.mark.parametrize("change", ["fingerprint", "url", "active", "uncertain"])
def test_service_preview_blocks_stale_or_unsafe_session(change: str) -> None:
    current = observation(controls=[link()])
    service, repository, browser = service_fixture(current)
    if change == "active":
        browser.get_session.return_value.state = BrowserSessionState.ACTIVE
    elif change == "uncertain":
        repository.get.return_value = repository.get.return_value.model_copy(
            update={"state": SupervisedPortalRunState.SUBMISSION_UNCERTAIN}
        )
    else:
        update = (
            {"page_fingerprint": "changed"}
            if change == "fingerprint"
            else {"url": current.url + "/other"}
        )
        browser.observe.return_value.observation = current.model_copy(update=update)
    with pytest.raises(SupervisedPortalStateError):
        service.preview_application_route(
            "run",
            "apply",
            SupervisedPortalLinkNavigationReview(
                expected_page_fingerprint=current.page_fingerprint
            ),
        )
    browser.execute_action.assert_not_called()
    repository.save.assert_not_called()


def test_api_exposes_route_and_form_previews_and_keeps_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JAP_API_TOKEN", "fixture-routing-token")
    get_settings.cache_clear()
    current = observation(controls=[link()])
    service, _, browser = service_fixture(current)
    app = create_app()
    app.dependency_overrides[get_supervised_portal_service] = lambda: service
    client = TestClient(app, headers={"X-Job-Apply-Pro-Token": "fixture-routing-token"})
    try:
        payload = {"expected_page_fingerprint": current.page_fingerprint}
        route = client.post(
            "/api/v1/portals/supervised/runs/run/links/apply/application-route", json=payload
        )
        assert route.status_code == 200
        assert route.json()["navigation_authorized"] is False
        plan = client.post(
            "/api/v1/portals/supervised/runs/run/full-application/preview", json=payload
        )
        assert plan.status_code == 200
        assert plan.json()["execution_authorized"] is False
        payload["expected_page_fingerprint"] = "stale"
        assert (
            client.post(
                "/api/v1/portals/supervised/runs/run/links/apply/application-route", json=payload
            ).status_code
            == 409
        )
        browser.execute_action.assert_not_called()
    finally:
        client.close()
        app.dependency_overrides.clear()
        get_settings.cache_clear()
