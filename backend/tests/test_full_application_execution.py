from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from job_apply_pro.api.routes.job_readiness import get_full_application_execution_service
from job_apply_pro.config import get_settings
from job_apply_pro.domain.applications import ApplicationFieldExecution, PortalFieldControlKind
from job_apply_pro.domain.full_application_execution import FullApplicationStepApproval
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.main import create_app
from job_apply_pro.services.full_application import FullApplicationService
from job_apply_pro.services.full_application_execution import FullApplicationExecutionService
from job_apply_pro.services.supervised_portals import (
    SupervisedPortalPolicyError,
    SupervisedPortalStateError,
)
from test_application_routing import field, next_button, observation, service_fixture
from test_field_execution import _fixture_service


def build_step(
    portal: PortalKind = PortalKind.LINKEDIN,
    action: str = "REVIEW_FIELD",
) -> tuple[FullApplicationExecutionService, FullApplicationStepApproval, dict[str, Mock]]:
    url = (
        "https://job-boards.greenhouse.io/acme/jobs/123"
        if portal is PortalKind.GREENHOUSE
        else "https://www.linkedin.com/jobs/apply"
    )
    field_values: dict[str, object] = {}
    if action == "REVIEW_NAVIGATION":
        field_values = {"will_validate": True, "constraint_satisfied": True}
    elif action == "REVIEW_DOCUMENT_UPLOAD":
        field_values = {"type": "file", "label": "Resume"}
    current = observation(
        url, page_type="APPLICATION_FORM", controls=[field(**field_values), next_button()]
    )
    _, repository, _ = service_fixture(current)
    run = repository.get.return_value
    plan = FullApplicationService().assess(portal, current, approved_origins=[current.origin])
    mocks = {
        name: Mock() for name in ["supervised", "fields", "greenhouse", "bindings", "applications"]
    }
    mocks["supervised"].get.return_value = run
    mocks["supervised"].review_full_application_form.return_value = plan
    mocks["applications"].get.return_value = Mock(id="application", workflow_id=run.workflow_id)
    mocks["bindings"].get.return_value = Mock(
        id="binding",
        application_id="application",
        control_key="first",
        portal=portal.value,
        page_fingerprint=current.page_fingerprint,
    )
    mocks["fields"].list_for_application.return_value = []
    mocks["fields"].execute.return_value = ApplicationFieldExecution(
        id="execution",
        binding_id="binding",
        application_id="application",
        application_answer_id="answer",
        answer_revision=1,
        supervised_run_id=run.id,
        browser_session_id="session",
        portal=portal.value,
        page_fingerprint_before=current.page_fingerprint,
        page_fingerprint_after="after",
        control_key="first",
        action_kind="FILL",
        verified=True,
        action_fingerprint="e" * 64,
        created_at=datetime.now(UTC),
    )
    mocks["greenhouse"].preview.return_value = Mock(workflow_id=run.workflow_id)
    mocks["greenhouse"].execute_form_action.return_value = run
    data: dict[str, object] = {
        "application_id": "application",
        "run_id": run.id,
        "control_key": "next" if action == "REVIEW_NAVIGATION" else "first",
        "action": action,
        "review_page_fingerprint": current.page_fingerprint,
        "plan_review_fingerprint": plan.review_fingerprint,
    }
    if action == "REVIEW_FIELD":
        data["field_approval"] = {
            "binding_id": "binding",
            "review_page_fingerprint": current.page_fingerprint,
            "confirmation_phrase": "EXECUTE APPROVED FIELD",
            "greenhouse_form_review_fingerprint": plan.greenhouse_form.review_fingerprint
            if plan.greenhouse_form
            else None,
        }
    else:
        data["greenhouse_approval"] = {
            "application_id": "application",
            "run_id": run.id,
            "control_key": data["control_key"],
            "action": action,
            "form_review_fingerprint": plan.greenhouse_form.review_fingerprint
            if plan.greenhouse_form
            else "a" * 64,
            "preview_fingerprint": "b" * 64,
            "confirmation_phrase": "ADVANCE REVIEWED GREENHOUSE FORM"
            if action == "REVIEW_NAVIGATION"
            else "UPLOAD REVIEWED GREENHOUSE DOCUMENT",
        }
    return (
        FullApplicationExecutionService(**mocks),
        FullApplicationStepApproval.model_validate(data),
        mocks,
    )


@pytest.mark.parametrize("portal", [PortalKind.LINKEDIN, PortalKind.GREENHOUSE])
def test_dispatches_only_the_exact_approved_field(portal: PortalKind) -> None:
    service, approval, mocks = build_step(portal)
    result = service.execute(approval)
    assert result.field_execution is not None and result.field_execution.verified
    assert result.capture_required
    mocks["fields"].execute.assert_called_once_with(approval.run_id, approval.field_approval)
    mocks["greenhouse"].execute_form_action.assert_not_called()
    if portal is PortalKind.GREENHOUSE:
        mocks["greenhouse"].preview.assert_called_once_with("application")


@pytest.mark.parametrize("action", ["REVIEW_DOCUMENT_UPLOAD", "REVIEW_NAVIGATION"])
def test_dispatches_greenhouse_actions_without_replacing_approvals(action: str) -> None:
    service, approval, mocks = build_step(PortalKind.GREENHOUSE, action)
    result = service.execute(approval)
    assert result.run is not None and result.capture_required
    mocks["greenhouse"].execute_form_action.assert_called_once_with(approval.greenhouse_approval)
    mocks["fields"].execute.assert_not_called()


@pytest.mark.parametrize("action", ["REVIEW_DOCUMENT_UPLOAD", "REVIEW_NAVIGATION"])
def test_generic_upload_or_navigation_never_inherits_greenhouse_authority(action: str) -> None:
    service, approval, mocks = build_step(PortalKind.LINKEDIN, action)
    with pytest.raises(SupervisedPortalPolicyError, match="only through reviewed Greenhouse"):
        service.execute(approval)
    mocks["fields"].execute.assert_not_called()
    mocks["greenhouse"].execute_form_action.assert_not_called()


@pytest.mark.parametrize(
    "changed", ["plan", "page", "control", "workflow", "binding", "portal", "attempted"]
)
def test_stale_mismatched_or_attempted_field_never_executes(changed: str) -> None:
    service, approval, mocks = build_step()
    if changed == "plan":
        approval = approval.model_copy(update={"plan_review_fingerprint": "f" * 64})
    elif changed == "page":
        approval = approval.model_copy(update={"review_page_fingerprint": "stale"})
    elif changed == "control":
        approval = approval.model_copy(update={"control_key": "other"})
    elif changed == "workflow":
        mocks["applications"].get.return_value.workflow_id = "other"
    elif changed == "binding":
        mocks["bindings"].get.return_value.application_id = "other"
    elif changed == "portal":
        mocks["bindings"].get.return_value.portal = "DICE"
    else:
        prior = mocks["fields"].execute.return_value.model_copy(update={"verified": False})
        mocks["fields"].list_for_application.return_value = [prior]
    with pytest.raises((SupervisedPortalStateError, SupervisedPortalPolicyError)):
        service.execute(approval)
    mocks["fields"].execute.assert_not_called()
    mocks["greenhouse"].execute_form_action.assert_not_called()


def test_navigation_holds_optional_legal_controls() -> None:
    service, approval, mocks = build_step(PortalKind.GREENHOUSE, "REVIEW_NAVIGATION")
    mocks["supervised"].review_full_application_form.return_value = mocks[
        "supervised"
    ].review_full_application_form.return_value.model_copy(update={"ready_to_advance": False})
    with pytest.raises(SupervisedPortalPolicyError, match="legal controls"):
        service.execute(approval)
    mocks["greenhouse"].execute_form_action.assert_not_called()


def test_rejects_final_submission_and_missing_existing_approval() -> None:
    _, approval, _ = build_step()
    with pytest.raises(ValidationError):
        FullApplicationStepApproval.model_validate(
            approval.model_dump() | {"action": "FINAL_SUBMISSION_GATE"}
        )
    with pytest.raises(ValidationError):
        FullApplicationStepApproval.model_validate(approval.model_dump() | {"field_approval": None})


def test_reuses_actual_field_engine_and_keeps_verification_and_duplicate_hold() -> None:
    fields, browser, _ = _fixture_service(binding_control_kind=PortalFieldControlKind.EMAIL)
    current = browser.observation.model_copy(update={"page_type": "APPLICATION_FORM"})
    plan = FullApplicationService().assess(
        PortalKind.LINKEDIN, current, approved_origins=[current.origin]
    )
    supervised = Mock()
    supervised.get.return_value = fields._supervised.get("run-1")
    supervised.review_full_application_form.return_value = plan
    service = FullApplicationExecutionService(
        supervised=supervised,
        fields=fields,
        greenhouse=Mock(),
        bindings=fields._bindings,
        applications=fields._applications,
    )
    approval = FullApplicationStepApproval.model_validate(
        {
            "application_id": "application-1",
            "run_id": "run-1",
            "control_key": "email-control",
            "action": "REVIEW_FIELD",
            "review_page_fingerprint": "page-v1",
            "plan_review_fingerprint": plan.review_fingerprint,
            "field_approval": {
                "binding_id": "binding-1",
                "review_page_fingerprint": "page-v1",
                "confirmation_phrase": "EXECUTE APPROVED FIELD",
            },
        }
    )
    result = service.execute(approval)
    assert result.field_execution is not None and result.field_execution.verified
    assert browser.takeovers == 1
    with pytest.raises(SupervisedPortalStateError, match="already attempted"):
        service.execute(approval)
    assert browser.takeovers == 1


def test_step_api_preserves_exact_approval_and_error_statuses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JAP_API_TOKEN", "fixture-step-token")
    get_settings.cache_clear()
    service, approval, mocks = build_step()
    app = create_app()
    app.dependency_overrides[get_full_application_execution_service] = lambda: service
    client = TestClient(app, headers={"X-Job-Apply-Pro-Token": "fixture-step-token"})
    path = "/api/v1/applications/application/job-review/full-application/step"
    try:
        response = client.post(path, json=approval.model_dump(mode="json"))
        assert response.status_code == 200 and response.json()["capture_required"] is True
        assert (
            client.post(
                path.replace("/application/", "/other/"), json=approval.model_dump(mode="json")
            ).status_code
            == 422
        )
        stale = approval.model_dump(mode="json") | {"plan_review_fingerprint": "f" * 64}
        assert client.post(path, json=stale).status_code == 409
        mocks["supervised"].review_full_application_form.side_effect = SupervisedPortalPolicyError(
            "disabled"
        )
        assert client.post(path, json=approval.model_dump(mode="json")).status_code == 403
    finally:
        client.close()
        app.dependency_overrides.clear()
        get_settings.cache_clear()


@pytest.mark.parametrize(
    "changed", ["application_id", "run_id", "control_key", "form_review_fingerprint"]
)
def test_greenhouse_nested_approval_cannot_change_the_reviewed_step(changed: str) -> None:
    service, approval, mocks = build_step(PortalKind.GREENHOUSE, "REVIEW_DOCUMENT_UPLOAD")
    nested = approval.greenhouse_approval
    assert nested is not None
    nested = nested.model_copy(
        update={changed: "f" * 64 if changed == "form_review_fingerprint" else "other"}
    )
    approval = approval.model_copy(update={"greenhouse_approval": nested})
    with pytest.raises(SupervisedPortalStateError):
        service.execute(approval)
    mocks["greenhouse"].execute_form_action.assert_not_called()


def test_greenhouse_readiness_change_blocks_even_a_previously_approved_field() -> None:
    from job_apply_pro.domain.greenhouse_application import GreenhouseApplicationLaunchError

    service, approval, mocks = build_step(PortalKind.GREENHOUSE)
    mocks["greenhouse"].preview.side_effect = GreenhouseApplicationLaunchError("source changed")
    with pytest.raises(GreenhouseApplicationLaunchError, match="source changed"):
        service.execute(approval)
    mocks["fields"].execute.assert_not_called()


def test_new_binding_cannot_replay_same_control_after_uncertain_attempt() -> None:
    service, approval, mocks = build_step()
    prior = mocks["fields"].execute.return_value.model_copy(
        update={"binding_id": "previous-binding", "verified": False}
    )
    mocks["fields"].list_for_application.return_value = [prior]
    with pytest.raises(SupervisedPortalStateError, match="already attempted"):
        service.execute(approval)
    mocks["fields"].execute.assert_not_called()


@pytest.mark.parametrize("action", ["REVIEW_DOCUMENT_UPLOAD", "REVIEW_NAVIGATION"])
def test_operation_verified_uses_only_new_exact_greenhouse_evidence(action: str) -> None:
    from job_apply_pro.domain.browser import BrowserActionKind
    from job_apply_pro.domain.portals import SupervisedPortalStepEvidence

    service, approval, mocks = build_step(PortalKind.GREENHOUSE, action)
    before = mocks["supervised"].get.return_value
    evidence = SupervisedPortalStepEvidence(
        id="new-operation",
        run_id=before.id,
        sequence=1,
        disposition=before.disposition,
        page_type="APPLICATION_FORM",
        before_fingerprint=before.page_fingerprint,
        after_fingerprint="after-operation",
        action_kind=BrowserActionKind.UPLOAD
        if action == "REVIEW_DOCUMENT_UPLOAD"
        else BrowserActionKind.CLICK,
        action_fingerprint="9" * 64,
        verified=True,
        created_at=datetime.now(UTC),
    )
    mocks["greenhouse"].execute_form_action.return_value = before.model_copy(
        update={"page_fingerprint": "after-operation", "evidence": [evidence]}
    )
    assert service.execute(approval).operation_verified


@pytest.mark.parametrize(
    "changed",
    [
        "missing",
        "old",
        "unverified",
        "kind",
        "before",
        "after",
        "sequence",
        "run",
        "multiple",
        "session",
    ],
)
def test_operation_verified_rejects_missing_old_ambiguous_or_mismatched_evidence(
    changed: str,
) -> None:
    from job_apply_pro.domain.browser import BrowserActionKind
    from job_apply_pro.domain.portals import SupervisedPortalStepEvidence

    service, approval, mocks = build_step(PortalKind.GREENHOUSE, "REVIEW_DOCUMENT_UPLOAD")
    before = mocks["supervised"].get.return_value
    evidence = SupervisedPortalStepEvidence(
        id="new-operation",
        run_id=before.id,
        sequence=1,
        disposition=before.disposition,
        page_type="APPLICATION_FORM",
        before_fingerprint=before.page_fingerprint,
        after_fingerprint="after-operation",
        action_kind=BrowserActionKind.UPLOAD,
        action_fingerprint="9" * 64,
        verified=True,
        created_at=datetime.now(UTC),
    )
    if changed in {"unverified", "kind", "before", "after", "sequence", "run"}:
        changes: dict[str, dict[str, object]] = {
            "unverified": {"verified": False},
            "kind": {"action_kind": BrowserActionKind.CLICK},
            "before": {"before_fingerprint": "other"},
            "after": {"after_fingerprint": "other"},
            "sequence": {"sequence": 9},
            "run": {"run_id": "other"},
        }
        evidence = evidence.model_copy(update=changes[changed])
    entries = [evidence]
    if changed == "missing":
        entries = []
    elif changed == "old":
        before = before.model_copy(update={"evidence": entries})
        mocks["supervised"].get.return_value = before
    elif changed == "multiple":
        entries.append(evidence.model_copy(update={"id": "second", "sequence": 2}))
    after = before.model_copy(update={"page_fingerprint": "after-operation", "evidence": entries})
    if changed == "session":
        after = after.model_copy(update={"browser_session_id": "other"})
    mocks["greenhouse"].execute_form_action.return_value = after
    assert not service.execute(approval).operation_verified


@pytest.mark.parametrize(
    "changed",
    ["verified", "control_key", "supervised_run_id", "page_fingerprint_before", "application_id"],
)
def test_field_operation_verified_requires_exact_execution_identity(changed: str) -> None:
    service, approval, mocks = build_step()
    result = mocks["fields"].execute.return_value
    assert service.execute(approval).operation_verified
    mocks["fields"].execute.return_value = result.model_copy(
        update={changed: False if changed == "verified" else "other"}
    )
    assert not service.execute(approval).operation_verified


def test_field_with_returned_error_is_never_operation_verified() -> None:
    service, approval, mocks = build_step()
    mocks["fields"].execute.return_value = mocks["fields"].execute.return_value.model_copy(
        update={"error": "synthetic-verification-error"}
    )
    result = service.execute(approval)
    assert not result.operation_verified


def test_common_dispatcher_uses_explicit_employer_binding_variant_only() -> None:
    from job_apply_pro.domain.employer_handoff import EmployerNativeStepApproval

    service, prior, mocks = build_step(PortalKind.GREENHOUSE, "REVIEW_DOCUMENT_UPLOAD")
    employer = Mock()
    service._employer = employer
    approval = FullApplicationStepApproval.model_validate(
        prior.model_dump()
        | {
            "greenhouse_approval": None,
            "employer_approval": EmployerNativeStepApproval(
                binding_id="employer-binding",
                expected_binding_revision=2,
                document_version_id="doc",
                document_sha256="d" * 64,
                confirmation_phrase="EXECUTE REVIEWED EMPLOYER STEP",
            ),
        }
    )
    service.execute(approval)
    employer.execute.assert_called_once_with(approval)
    mocks["greenhouse"].preview.assert_not_called()
    with pytest.raises(ValidationError):
        FullApplicationStepApproval.model_validate(
            prior.model_dump() | {"employer_approval": approval.employer_approval}
        )
