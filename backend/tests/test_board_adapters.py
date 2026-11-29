from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

import pytest

from job_apply_pro.domain.board_adapters import BoardApplicationMode, BoardDisposition, BoardStage
from job_apply_pro.domain.browser import (
    BrowserHeading,
    BrowserObservation,
    BrowserObservedControl,
    BrowserStructuredJobPosting,
)
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.portals.board_adapters import BoardAdapter, BoardAdapterError

URLS = {
    PortalKind.LINKEDIN: "https://www.linkedin.com/jobs/view/1234567890",
    PortalKind.INDEED: "https://www.indeed.com/viewjob?jk=0123456789abcdef",
    PortalKind.DICE: "https://www.dice.com/job-detail/12345678-1234-1234-1234-123456789abc",
    PortalKind.CAREERBUILDER: "https://www.careerbuilder.com/job/J3M0123456789ABCDEF",
    PortalKind.MONSTER: "https://www.monster.com/job-openings/software-engineer--12345678-1234-1234-1234-123456789abc",
    PortalKind.GLASSDOOR: "https://www.glassdoor.com/job-listing/software-engineer-example-JV_IC123_KO0_17.htm?jl=1001234567890",
    PortalKind.ZIPRECRUITER: "https://www.ziprecruiter.com/jobs/example-company/software-engineer?jid=0123456789abcdef",
}


def control(key: str, label: str, *, tag: str = "button", **kwargs: Any) -> BrowserObservedControl:
    return BrowserObservedControl.model_validate(
        {
            "index": 0,
            "control_key": key,
            "tag": tag,
            "label": label,
            "visible": True,
            **kwargs,
        }
    )


def observation(portal: PortalKind, **kwargs: Any) -> BrowserObservation:
    url = str(kwargs.pop("url", URLS[portal]))
    data: dict[str, Any] = {
        "sequence": 1,
        "url": url,
        "title": "Sanitized board fixture",
        "origin": f"https://{urlsplit(url).hostname}",
        "page_type": "UNKNOWN",
        "page_fingerprint": "sanitized-page-1",
        "tabs": [],
        "headings": [BrowserHeading(level=1, text="Software engineer")],
        "accessibility_snapshot": "",
        "visible_text": "Sanitized posting",
        "controls": [],
        "validation_errors": [],
        "modals": [],
        "console_errors": [],
        "network_failures": [],
        "upload_status": [],
        "download_status": [],
        "screenshot_path": "sanitized.png",
        "observed_at": datetime(2026, 11, 5, tzinfo=UTC),
        **kwargs,
    }
    return BrowserObservation.model_validate(data)


@pytest.mark.parametrize("portal", URLS)
def test_provider_identity_and_real_unknown_page_type(portal: PortalKind) -> None:
    adapter = BoardAdapter(portal)
    identity = adapter.identify_job(URLS[portal])
    result = adapter.assess(observation(portal))
    assert identity.portal is portal
    assert result.job == identity
    assert result.stage is BoardStage.JOB_DETAIL
    assert result.disposition is BoardDisposition.READ_ONLY
    assert not result.production_validated
    assert len(result.assessment_fingerprint) == 64


@pytest.mark.parametrize(
    "url",
    [
        "https://www.linkedin.com/jobs/view/1234567890?currentJobId=999",
        "https://www.linkedin.com/jobs/view/1234567890?currentJobId=1234567890&currentJobId=999",
        "https://linkedin.com.evil.example/jobs/view/1234567890",
        "https://foo.linkedin.com/jobs/view/1234567890",
        "https://www.linkedin.com@evil.example/jobs/view/1234567890",
        "https://user@www.linkedin.com/jobs/view/1234567890",
        "https://www.linkedin.com:444/jobs/view/1234567890",
        "http://www.linkedin.com/jobs/view/1234567890",
        "https://www.linkedin.com/jobs/view/01234567890",
        "https://www.linkedin.com/jobs/view/1234567890#other",
        " https://www.linkedin.com/jobs/view/1234567890",
        "https://www.linkedin.com/jobs/view/1234567890\n",
        "https://www.linkedin.com\\evil.example/jobs/view/1234567890",
    ],
)
def test_identity_rejects_unsafe_or_ambiguous_sources(url: str) -> None:
    with pytest.raises(BoardAdapterError):
        BoardAdapter(PortalKind.LINKEDIN).identify_job(url)


@pytest.mark.parametrize(
    "portal,url",
    [
        (
            PortalKind.INDEED,
            "https://www.indeed.com/viewjob?jk=0123456789abcdef&jk=0123456789abcdef",
        ),
        (PortalKind.INDEED, "https://www.indeed.com/viewjob?jk=not-a-job"),
        (PortalKind.INDEED, "https://www.indeed.com/rc/clk?jk=0123456789abcdef"),
        (PortalKind.DICE, "https://www.dice.com/job-detail/not-a-uuid"),
    ],
)
def test_provider_specific_identity_rejections(portal: PortalKind, url: str) -> None:
    with pytest.raises(BoardAdapterError):
        BoardAdapter(portal).identify_job(url)


@pytest.mark.parametrize("portal", URLS)
def test_structured_posting_binds_job_identity_and_visible_title(portal: PortalKind) -> None:
    adapter = BoardAdapter(portal)
    identity = adapter.identify_job(URLS[portal])
    page = observation(
        portal,
        structured_job_postings_complete=True,
        structured_job_postings=[
            BrowserStructuredJobPosting(
                title="Software engineer",
                employer="Example Corp",
                description="Build software",
                source_url=URLS[portal],
                identifier=identity.external_id,
            ),
        ],
    )
    result = adapter.assess(page)
    assert result.posting is not None
    assert result.posting.external_id == identity.external_id
    assert result.posting.requirements == []
    assert result.disposition is BoardDisposition.READ_ONLY
    variants: list[dict[str, Any]] = [
        {"structured_job_postings_complete": False},
        {"headings": [BrowserHeading(level=1, text="Another job")]},
        {"structured_job_postings": [page.structured_job_postings[0]] * 2},
    ]
    for changes in variants:
        with pytest.raises(BoardAdapterError):
            adapter.extract_posting(page.model_copy(update=changes))


@pytest.mark.parametrize(
    "portal,label",
    [
        (PortalKind.LINKEDIN, "Easy Apply"),
        (PortalKind.INDEED, "Apply now"),
        (PortalKind.DICE, "Easy Apply"),
    ],
)
def test_exact_quick_apply_control_is_a_plan_not_execution(portal: PortalKind, label: str) -> None:
    result = BoardAdapter(portal).assess(observation(portal, controls=[control("launch", label)]))
    assert result.disposition is BoardDisposition.PLAN_AVAILABLE
    assert result.launch_routes[0].mode is BoardApplicationMode.QUICK_APPLY
    assert result.launch_routes[0].control_key == "launch"
    assert result.launch_routes[0].target_url is None
    assert result.form is None


@pytest.mark.parametrize("portal", URLS)
def test_employer_apply_link_handoff_uses_only_exact_observed_url(portal: PortalKind) -> None:
    target = "https://careers.example.com/jobs/123"
    result = BoardAdapter(portal).assess(
        observation(
            portal,
            controls=[
                control("external", "Apply", tag="a", href=target, resolved_href=target),
            ],
        )
    )
    route = result.launch_routes[0]
    assert result.disposition is BoardDisposition.HANDOFF_REQUIRED
    assert route.mode is BoardApplicationMode.EMPLOYER_HANDOFF
    assert route.target_url == target
    assert route.requires_origin_review


@pytest.mark.parametrize(
    "flag", ["href_has_query", "href_has_fragment", "href_has_credentials", "href_download"]
)
def test_redacted_destination_is_never_reconstructed(flag: str) -> None:
    target = "https://careers.example.com/jobs/123"
    result = BoardAdapter(PortalKind.LINKEDIN).assess(
        observation(
            PortalKind.LINKEDIN,
            controls=[
                control("external", "Apply", tag="a", resolved_href=target, **{flag: True}),
            ],
        )
    )
    assert not result.launch_routes
    assert any("redacted" in reason for reason in result.reasons)


@pytest.mark.parametrize(
    "target",
    [
        "http://careers.example.com/job",
        "javascript:submit()",
        "https://localhost/job",
        "https://127.0.0.1/job",
        "https://10.0.0.1/job",
        "https://careers.local/job",
    ],
)
def test_unsafe_launch_target_is_not_a_route(target: str) -> None:
    result = BoardAdapter(PortalKind.LINKEDIN).assess(
        observation(
            PortalKind.LINKEDIN,
            controls=[
                control("external", "Apply", tag="a", resolved_href=target),
            ],
        )
    )
    assert not result.launch_routes


@pytest.mark.parametrize("flag", ["disabled", "read_only", "busy", "inert", "accessibility_hidden"])
def test_unavailable_launch_control_not_used(flag: str) -> None:
    flags: dict[str, Any] = {flag: True}
    result = BoardAdapter(PortalKind.DICE).assess(
        observation(
            PortalKind.DICE,
            controls=[
                control("launch", "Easy Apply", **flags),
            ],
        )
    )
    assert not result.launch_routes


def test_ambiguous_launch_locator_is_not_selected() -> None:
    result = BoardAdapter(PortalKind.LINKEDIN).assess(
        observation(
            PortalKind.LINKEDIN,
            controls=[
                control("one", "Easy Apply"),
                control("two", "Easy Apply"),
            ],
        )
    )
    assert not result.launch_routes
    assert any("ambiguous" in reason for reason in result.reasons)


@pytest.mark.parametrize("portal", URLS)
def test_multistep_contact_document_questionnaire_and_review_plans(portal: PortalKind) -> None:
    adapter = BoardAdapter(portal)
    field = control(
        "name", "Full name", tag="input", type="text", required=True, will_validate=True
    )
    next_button = control("next", "Next")
    page = observation(
        portal,
        headings=[BrowserHeading(level=2, text="Contact information")],
        controls=[field, next_button],
    )
    contact = adapter.assess(page)
    assert contact.stage is BoardStage.APPLICATION
    assert contact.form is not None
    assert contact.form.field_control_keys == ["name"]
    assert contact.form.unsatisfied_required_control_keys == ["name"]
    assert not contact.form.ready_for_reviewed_navigation
    satisfied = field.model_copy(update={"constraint_satisfied": True})
    ready = adapter.assess(page.model_copy(update={"controls": [satisfied, next_button]}))
    assert ready.form is not None and ready.form.ready_for_reviewed_navigation
    assert ready.assessment_fingerprint != contact.assessment_fingerprint
    assert not ready.form.submission_authorized
    upload = adapter.assess(
        page.model_copy(
            update={
                "page_type": "DOCUMENT_UPLOAD",
                "controls": [
                    control("resume", "Resume", tag="input", type="file", required=True),
                    next_button,
                ],
            }
        )
    )
    assert upload.stage is BoardStage.DOCUMENTS
    assert upload.form is not None and upload.form.upload_control_keys == ["resume"]
    assert not upload.form.ready_for_reviewed_navigation
    questions = adapter.assess(page.model_copy(update={"page_type": "QUESTIONNAIRE"}))
    assert questions.stage is BoardStage.QUESTIONS
    review = adapter.assess(
        page.model_copy(
            update={
                "headings": [BrowserHeading(level=2, text="Review your application")],
                "controls": [control("submit", "Submit application")],
            }
        )
    )
    assert review.stage is BoardStage.REVIEW
    assert review.disposition is BoardDisposition.FINAL_SUBMISSION_GATE
    assert review.form is not None and review.form.submission_control_key == "submit"
    assert not review.form.submission_authorized


@pytest.mark.parametrize(
    "page_type,heading",
    [
        ("CAPTCHA", "Verify you are human"),
        ("MFA", "Verification code"),
        ("LOGIN", "Sign in to continue"),
        ("ASSESSMENT", "Complete an assessment"),
    ],
)
def test_protective_challenges_override_apply_controls(page_type: str, heading: str) -> None:
    result = BoardAdapter(PortalKind.LINKEDIN).assess(
        observation(
            PortalKind.LINKEDIN,
            page_type=page_type,
            headings=[BrowserHeading(level=1, text=heading)],
            controls=[control("launch", "Easy Apply")],
        )
    )
    assert result.disposition is BoardDisposition.USER_INTERVENTION
    assert result.reasons == [page_type]
    assert not result.launch_routes and result.form is None


def test_unknown_page_type_challenge_is_detected_without_fixture_hint() -> None:
    result = BoardAdapter(PortalKind.DICE).assess(
        observation(
            PortalKind.DICE,
            headings=[BrowserHeading(level=1, text="Verify you are human")],
            controls=[control("launch", "Easy Apply")],
        )
    )
    assert result.reasons == ["CAPTCHA"]


def test_legal_custom_and_invalid_fields_block_navigation() -> None:
    page = observation(
        PortalKind.LINKEDIN,
        page_type="APPLICATION_FORM",
        controls=[
            control(
                "name",
                "Name",
                tag="input",
                required=True,
                will_validate=True,
                constraint_satisfied=True,
            ),
            control("consent", "I agree to terms", tag="input", type="checkbox", required=True),
            control("widget", "Country", tag="div", role="combobox", required=True),
            control("next", "Next"),
        ],
    )
    result = BoardAdapter(PortalKind.LINKEDIN).assess(page)
    assert result.disposition is BoardDisposition.USER_INTERVENTION
    assert result.form is not None
    assert set(result.form.intervention_control_keys) == {"consent", "widget"}
    assert not result.form.ready_for_reviewed_navigation
    result = BoardAdapter(PortalKind.LINKEDIN).assess(
        page.model_copy(
            update={
                "controls": [page.controls[0], page.controls[-1]],
                "validation_errors": ["Name invalid"],
            }
        )
    )
    assert result.form is not None and not result.form.ready_for_reviewed_navigation


def test_confirmation_text_is_not_proof_of_submission() -> None:
    result = BoardAdapter(PortalKind.LINKEDIN).assess(
        observation(
            PortalKind.LINKEDIN,
            headings=[BrowserHeading(level=1, text="Application submitted")],
        )
    )
    assert result.disposition is BoardDisposition.CONFIRMATION_UNVERIFIED
    assert result.form is None and not result.launch_routes


def test_origin_or_job_change_and_duplicate_inventory_fail_closed() -> None:
    adapter = BoardAdapter(PortalKind.LINKEDIN)
    page = observation(PortalKind.LINKEDIN)
    with pytest.raises(BoardAdapterError, match="origin"):
        adapter.assess(page.model_copy(update={"origin": "https://linkedin.com"}))
    with pytest.raises(BoardAdapterError, match="changed"):
        adapter.assess(
            page, expected_job=adapter.identify_job("https://www.linkedin.com/jobs/view/999")
        )
    with pytest.raises(BoardAdapterError, match="unique"):
        adapter.assess(page.model_copy(update={"controls": [control("same", "Next")] * 2}))


def test_unbound_indeed_form_does_not_inherit_prior_job_authority() -> None:
    adapter = BoardAdapter(PortalKind.INDEED)
    result = adapter.assess(
        observation(
            PortalKind.INDEED,
            url="https://smartapply.indeed.com/beta/indeedapply/form/contact-info",
            page_type="APPLICATION_FORM",
            controls=[control("name", "Full name", tag="input")],
        ),
        expected_job=adapter.identify_job(URLS[PortalKind.INDEED]),
    )
    assert result.disposition is BoardDisposition.UNSUPPORTED
    assert result.form is None
    assert "rebind" in result.reasons[0]


def test_unimplemented_portal_does_not_claim_an_adapter() -> None:
    with pytest.raises(BoardAdapterError):
        BoardAdapter(PortalKind.WORKDAY)


@pytest.mark.parametrize(
    "portal,label",
    [
        (PortalKind.CAREERBUILDER, "Quick Apply"),
        (PortalKind.MONSTER, "Quick Apply"),
        (PortalKind.GLASSDOOR, "Easy Apply"),
        (PortalKind.ZIPRECRUITER, "Quick Apply"),
    ],
)
def test_remaining_board_launch_plans(portal: PortalKind, label: str) -> None:
    result = BoardAdapter(portal).assess(observation(portal, controls=[control("launch", label)]))
    assert result.launch_routes[0].mode is BoardApplicationMode.QUICK_APPLY
    assert result.launch_routes[0].requires_origin_review


@pytest.mark.parametrize("label", ["1-Click Apply", "One-Click Apply"])
def test_one_click_apply_is_submission_gate_not_launch(label: str) -> None:
    result = BoardAdapter(PortalKind.ZIPRECRUITER).assess(
        observation(
            PortalKind.ZIPRECRUITER,
            controls=[control("one-click", label)],
        )
    )
    assert result.disposition is BoardDisposition.FINAL_SUBMISSION_GATE
    assert not result.launch_routes
    assert result.form is not None
    assert result.form.submission_control_key == "one-click"
    assert not result.form.submission_authorized


@pytest.mark.parametrize("flag", ["visible", "accessibility_hidden", "disabled", "inert"])
def test_hidden_or_unavailable_required_field_blocks_navigation(flag: str) -> None:
    flags: dict[str, Any] = {flag: flag != "visible"}
    result = BoardAdapter(PortalKind.LINKEDIN).assess(
        observation(
            PortalKind.LINKEDIN,
            page_type="APPLICATION_FORM",
            controls=[
                control("hidden", "Required field", tag="input", required=True, **flags),
                control("next", "Next"),
            ],
        )
    )
    assert result.form is not None
    assert not result.form.ready_for_reviewed_navigation
    assert result.form.intervention_control_keys == ["hidden"]
    assert result.form.unsatisfied_required_control_keys == ["hidden"]


def test_duplicate_field_locators_do_not_produce_executable_fields() -> None:
    result = BoardAdapter(PortalKind.LINKEDIN).assess(
        observation(
            PortalKind.LINKEDIN,
            page_type="APPLICATION_FORM",
            controls=[
                control("first", "Name", tag="input", required=True),
                control("second", "Name", tag="input", required=True),
                control("next", "Next"),
            ],
        )
    )
    assert result.form is not None
    assert not result.form.field_control_keys
    assert result.form.intervention_control_keys == ["first", "second"]
    assert not result.form.ready_for_reviewed_navigation


def test_multiple_navigation_or_submit_controls_are_never_selected() -> None:
    page = observation(
        PortalKind.DICE,
        page_type="APPLICATION_FORM",
        controls=[
            control(
                "name",
                "Name",
                tag="input",
                required=True,
                will_validate=True,
                constraint_satisfied=True,
            ),
            control("next-1", "Next"),
            control("next-2", "Continue"),
            control("submit-1", "Submit application"),
            control("submit-2", "Send application"),
        ],
    )
    result = BoardAdapter(PortalKind.DICE).assess(page)
    assert result.form is not None
    assert result.form.navigation_control_key is None
    assert result.form.submission_control_key is None
    assert not result.form.ready_for_reviewed_navigation


@pytest.mark.parametrize("portal", [PortalKind.GLASSDOOR, PortalKind.ZIPRECRUITER])
def test_conflicting_public_job_key_is_not_an_identity(portal: PortalKind) -> None:
    suffix = "&jl=9999999999999" if portal is PortalKind.GLASSDOOR else "&jid=aaaaaaaaaaaaaaaa"
    with pytest.raises(BoardAdapterError):
        BoardAdapter(portal).identify_job(URLS[portal] + suffix)


def test_catalog_defaults_remain_disabled() -> None:
    from job_apply_pro.portals.board_adapters import SUPPORTED_BOARDS
    from job_apply_pro.portals.catalog import PortalCatalog

    assert set(SUPPORTED_BOARDS) == set(URLS)
    for portal in SUPPORTED_BOARDS:
        definition = PortalCatalog().get(portal)
        assert definition.production_enabled is False
        assert definition.live_validated_page_types == []


@pytest.mark.parametrize("portal", URLS)
def test_browser_jsonld_parser_feeds_adapter_with_exact_public_identity(portal: PortalKind) -> None:
    import json

    from job_apply_pro.browser.structured_jobs import parse_structured_job_postings

    adapter = BoardAdapter(portal)
    job = adapter.identify_job(URLS[portal])
    payload = {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        "title": "Software engineer",
        "hiringOrganization": {"name": "Example Corp"},
        "description": "<p>Build <strong>software</strong>.</p>",
        "url": URLS[portal],
        "identifier": {"value": job.external_id},
    }
    postings, complete = parse_structured_job_postings([json.dumps(payload)], complete=True)
    assert complete and len(postings) == 1
    result = adapter.assess(
        observation(
            portal,
            structured_job_postings=postings,
            structured_job_postings_complete=complete,
        )
    )
    assert result.posting is not None
    assert result.posting.external_id == job.external_id
    assert result.posting.description == "Build software."


def test_browser_parser_rejection_cannot_become_an_importable_posting() -> None:
    import json

    from job_apply_pro.browser.structured_jobs import parse_structured_job_postings

    payload = {
        "@type": "JobPosting",
        "title": "Software engineer",
        "hiringOrganization": {"name": "Example Corp"},
        "description": "Build software",
        "url": URLS[PortalKind.INDEED] + "&token=not-public",
    }
    postings, complete = parse_structured_job_postings([json.dumps(payload)], complete=True)
    result = BoardAdapter(PortalKind.INDEED).assess(
        observation(
            PortalKind.INDEED,
            structured_job_postings=postings,
            structured_job_postings_complete=complete,
        )
    )
    assert result.posting is None
    assert result.disposition is BoardDisposition.READ_ONLY
