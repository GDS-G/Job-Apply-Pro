import pytest

from job_apply_pro.domain.browser import BrowserControlKind, BrowserHeading
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.services.application_observation import infer_application_page_type
from job_apply_pro.services.full_application import FullApplicationService
from job_apply_pro.services.greenhouse_form import GreenhouseFormContractService
from test_application_routing import field, next_button, observation


@pytest.mark.parametrize(
    ("heading", "kind", "stage"),
    [
        ("Apply for this job", "text", "APPLICATION_FORM"),
        ("Personal Information", "text", "APPLICATION_FORM"),
        ("My Information", "text", "APPLICATION_FORM"),
        ("Application questions", "text", "QUESTIONNAIRE"),
        ("Upload resume", "file", "DOCUMENT_UPLOAD"),
        ("Review your application", "text", "SUBMISSION_REVIEW"),
    ],
)
def test_infers_unknown_real_page_from_heading_and_native_controls(
    heading: str,
    kind: str,
    stage: str,
) -> None:
    current = observation(
        "https://careers.acme.example/apply",
        page_type="UNKNOWN",
        controls=[
            field(type=kind, label="Resume" if kind == "file" else "First name"),
            next_button(label="Submit application" if stage == "SUBMISSION_REVIEW" else "Continue"),
        ],
    ).model_copy(update={"headings": [BrowserHeading(level=2, text=heading)]})
    assert infer_application_page_type(current) == stage
    plan = FullApplicationService().assess(
        PortalKind.COMPANY_CAREERS, current, approved_origins=[current.origin]
    )
    assert plan.supported
    assert plan.page_type == stage
    assert not plan.execution_authorized


def test_does_not_infer_from_body_copy_or_newsletter() -> None:
    current = observation(
        "https://careers.acme.example/apply",
        page_type="UNKNOWN",
        controls=[
            field(label="Email"),
            next_button(label="Submit"),
        ],
    ).model_copy(update={"visible_text": "Apply for this job"})
    assert infer_application_page_type(current) == "UNKNOWN"
    current = current.model_copy(update={"headings": [BrowserHeading(level=1, text="Newsletter")]})
    assert infer_application_page_type(current) == "UNKNOWN"


def test_greenhouse_uses_same_real_page_inference() -> None:
    current = observation(
        "https://job-boards.greenhouse.io/acme/jobs/123",
        page_type="UNKNOWN",
        controls=[field(), next_button()],
    ).model_copy(update={"headings": [BrowserHeading(level=2, text="Apply for this job")]})
    greenhouse = GreenhouseFormContractService().assess(current)
    assert greenhouse.page_type == "APPLICATION_FORM"
    assert (
        FullApplicationService()
        .assess(PortalKind.GREENHOUSE, current, approved_origins=[current.origin])
        .greenhouse_form
        == greenhouse
    )


@pytest.mark.parametrize("portal", [PortalKind.COMPANY_CAREERS, PortalKind.GREENHOUSE])
@pytest.mark.parametrize("unsafe", ["inexact", "duplicate_locator", "optional_legal", "signature"])
def test_unsafe_or_optional_legal_controls_never_allow_advance(
    portal: PortalKind, unsafe: str
) -> None:
    host = "job-boards.greenhouse.io" if portal is PortalKind.GREENHOUSE else "careers.acme.example"
    current = observation(
        f"https://{host}/acme/jobs/123",
        page_type="APPLICATION_FORM",
        controls=[
            field(will_validate=True, constraint_satisfied=True),
            next_button(),
        ],
    )
    controls = list(current.controls)
    if unsafe == "inexact":
        locator = controls[1].locator
        assert locator is not None
        controls[1] = controls[1].model_copy(
            update={"locator": locator.model_copy(update={"exact": False})}
        )
    elif unsafe == "duplicate_locator":
        controls.append(controls[1].model_copy(update={"control_key": "next-other", "index": 3}))
    else:
        extra = controls[0].model_copy(
            update={
                "index": 3,
                "control_key": "legal",
                "required": False,
                "legal_attestation": unsafe == "optional_legal",
                "kind": BrowserControlKind.SIGNATURE
                if unsafe == "signature"
                else BrowserControlKind.CHECKBOX,
            }
        )
        controls.append(extra)
    current = current.model_copy(update={"controls": controls})
    plan = FullApplicationService().assess(portal, current, approved_origins=[current.origin])
    assert not plan.ready_to_advance
    if portal is PortalKind.GREENHOUSE:
        assert not GreenhouseFormContractService().assess(current).ready_to_advance


def test_inference_never_invents_confirmation() -> None:
    current = observation(
        "https://careers.acme.example/apply",
        page_type="UNKNOWN",
        controls=[
            field(will_validate=True, constraint_satisfied=True),
            next_button(),
        ],
    ).model_copy(update={"headings": [BrowserHeading(level=1, text="Application received")]})
    assert infer_application_page_type(current) == "UNKNOWN"


@pytest.mark.parametrize("matched", [True, False])
def test_route_uses_only_fresh_provider_metadata_for_unknown_pages(matched: bool) -> None:
    from job_apply_pro.domain.portals import PortalCapability, PortalPageMatch
    from job_apply_pro.services.supervised_portals import SupervisedPortalPolicyError
    from test_application_routing import link, service_fixture

    current = observation(controls=[link()], page_type="UNKNOWN")
    service, repository, browser = service_fixture(current)
    if matched:
        repository.get.return_value = repository.get.return_value.model_copy(
            update={
                "current_match": PortalPageMatch(
                    portal=PortalKind.LINKEDIN,
                    capability=PortalCapability.JOB_EXTRACTION,
                    page_type="JOB_DETAIL",
                    confidence=1.0,
                    matched_signals=["provider identity"],
                    page_fingerprint=current.page_fingerprint,
                    requires_user_intervention=False,
                )
            }
        )
    from job_apply_pro.domain.portals import SupervisedPortalLinkNavigationReview

    review = SupervisedPortalLinkNavigationReview(
        expected_page_fingerprint=current.page_fingerprint
    )
    if matched:
        assert (
            service.preview_application_route("run", "apply", review).target_portal
            is PortalKind.GREENHOUSE
        )
    else:
        with pytest.raises(SupervisedPortalPolicyError):
            service.preview_application_route("run", "apply", review)
    browser.execute_action.assert_not_called()


@pytest.mark.parametrize("heading", ["Review application", "Review your application"])
def test_summary_only_review_uses_exact_heading_and_unique_final_control(heading: str) -> None:
    current = observation(
        "https://careers.acme.example/apply",
        page_type="UNKNOWN",
        controls=[next_button(label="Submit application")],
    ).model_copy(update={"headings": [BrowserHeading(level=2, text=heading)]})
    assert infer_application_page_type(current) == "SUBMISSION_REVIEW"
    plan = FullApplicationService().assess(
        PortalKind.COMPANY_CAREERS, current, approved_origins=[current.origin]
    )
    assert not plan.ready_to_advance and not plan.execution_authorized
    duplicate = current.model_copy(
        update={
            "controls": [
                *current.controls,
                current.controls[0].model_copy(update={"control_key": "other"}),
            ]
        }
    )
    assert infer_application_page_type(duplicate) == "UNKNOWN"


@pytest.mark.parametrize("tag", ["textarea", "select"])
def test_application_questionnaire_supports_native_custom_question_labels(tag: str) -> None:
    current = observation(
        "https://careers.acme.example/apply",
        page_type="UNKNOWN",
        controls=[
            field(tag=tag, label="Why are you interested in this role?"),
            next_button(),
        ],
    ).model_copy(update={"headings": [BrowserHeading(level=2, text="Additional questions")]})
    assert infer_application_page_type(current) == "QUESTIONNAIRE"
    absent = current.model_copy(update={"controls": [current.controls[1]]})
    assert infer_application_page_type(absent) == "UNKNOWN"


def test_summary_review_keeps_legal_controls_and_confirmation_gated() -> None:
    current = observation(
        "https://careers.acme.example/apply",
        page_type="UNKNOWN",
        controls=[
            next_button(label="Submit application"),
            field(
                index=3,
                control_key="legal",
                label="I certify",
                type="checkbox",
                legal_attestation=True,
                required=False,
            ),
        ],
    ).model_copy(update={"headings": [BrowserHeading(level=2, text="Review application")]})
    plan = FullApplicationService().assess(
        PortalKind.COMPANY_CAREERS, current, approved_origins=[current.origin]
    )
    assert not plan.ready_to_advance and not plan.execution_authorized
    assert any("attestations" in message for message in plan.missing_requirements)
    done = current.model_copy(
        update={"headings": [BrowserHeading(level=2, text="Application received")]}
    )
    assert infer_application_page_type(done) == "UNKNOWN"
