import pytest
from sqlalchemy.orm import Session

from job_apply_pro.domain.browser import BrowserHeading
from job_apply_pro.domain.portals import (
    PortalCapability,
    PortalInterventionReason,
    PortalKind,
    SupervisedPortalDisposition,
    SupervisedPortalRunState,
)
from job_apply_pro.portals.native_observation import native_observation_match
from test_board_adapters import URLS, control, observation
from test_supervised_portal_execution import _Browser, _service


@pytest.mark.parametrize("portal", URLS)
def test_native_board_pages_reach_supervised_readonly_state(
    session: Session, portal: PortalKind
) -> None:
    captured = observation(portal)
    browser = _Browser(captured)
    service = _service(session, browser, allowed_portals={portal})
    match, state, disposition, reasons = service._classify(portal, captured)
    assert match is not None
    assert match.portal is portal
    assert match.page_type == "JOB_DETAIL"
    assert match.capability is PortalCapability.JOB_EXTRACTION
    assert match.page_fingerprint == captured.page_fingerprint
    assert state is SupervisedPortalRunState.AWAITING_USER
    assert disposition is SupervisedPortalDisposition.USER_ACTION_REQUIRED
    assert reasons == [PortalInterventionReason.USER_TAKEOVER]
    assert browser.executed == []


@pytest.mark.parametrize(
    "heading, reason",
    [
        ("Sign in", PortalInterventionReason.LOGIN),
        ("Verification code", PortalInterventionReason.MFA),
        ("Security check", PortalInterventionReason.CAPTCHA),
        ("Complete an assessment", PortalInterventionReason.ASSESSMENT),
    ],
)
def test_native_board_challenge_still_requires_intervention(
    session: Session,
    heading: str,
    reason: PortalInterventionReason,
) -> None:
    captured = observation(PortalKind.LINKEDIN, headings=[BrowserHeading(level=1, text=heading)])
    browser = _Browser(captured)
    match, state, _, reasons = _service(session, browser)._classify(PortalKind.LINKEDIN, captured)
    assert match is not None
    assert state is SupervisedPortalRunState.INTERVENTION_REQUIRED
    assert reasons == [reason]
    assert browser.executed == []


def test_native_optional_attestation_is_not_skipped(session: Session) -> None:
    captured = observation(
        PortalKind.LINKEDIN,
        headings=[BrowserHeading(level=1, text="Apply to Example")],
        controls=[
            control(
                "legal",
                "I certify this application",
                tag="input",
                input_type="checkbox",
                legal_attestation=True,
            ),
            control("next", "Continue"),
        ],
    )
    browser = _Browser(captured)
    _, state, _, reasons = _service(session, browser)._classify(PortalKind.LINKEDIN, captured)
    assert state is SupervisedPortalRunState.INTERVENTION_REQUIRED
    assert reasons == [PortalInterventionReason.LEGAL_ATTESTATION]
    assert browser.executed == []


def test_native_recognition_never_infers_confirmation() -> None:
    captured = observation(
        PortalKind.LINKEDIN,
        headings=[BrowserHeading(level=1, text="Application submitted")],
    )
    assert native_observation_match(PortalKind.LINKEDIN, captured) is None


def test_native_recognition_keeps_existing_explicit_contracts() -> None:
    assert (
        native_observation_match(
            PortalKind.LINKEDIN, observation(PortalKind.LINKEDIN, page_type="JOB_DETAIL")
        )
        is None
    )


def test_native_recognition_rejects_foreign_origin() -> None:
    assert native_observation_match(PortalKind.INDEED, observation(PortalKind.LINKEDIN)) is None


@pytest.mark.parametrize(
    "portal,url",
    [
        (PortalKind.GREENHOUSE, "https://job-boards.greenhouse.io/example/jobs/123"),
        (PortalKind.WORKDAY, "https://example.myworkdayjobs.com/jobs/software-engineer"),
        (PortalKind.TALEO, "https://example.taleo.net/careersection/jobdetail"),
        (PortalKind.COMPANY_CAREERS, "https://careers.example.com/apply"),
    ],
)
def test_native_employer_application_is_recognized_without_fixture_tags(
    session: Session,
    portal: PortalKind,
    url: str,
) -> None:
    from test_application_routing import field, next_button
    from test_application_routing import observation as form_observation

    captured = form_observation(
        url,
        page_type="UNKNOWN",
        controls=[field(), next_button()],
    ).model_copy(update={"headings": [BrowserHeading(level=2, text="Personal Information")]})
    browser = _Browser(captured)
    match, state, _, _ = _service(session, browser, allowed_portals={portal})._classify(
        portal, captured
    )
    assert match is not None
    assert match.portal is portal
    assert match.page_type == "APPLICATION_FORM"
    assert state is SupervisedPortalRunState.AWAITING_USER
    assert browser.executed == []
