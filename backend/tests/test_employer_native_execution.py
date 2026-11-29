from pathlib import Path
from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from job_apply_pro.domain.browser import BrowserActionResult, BrowserSessionState
from job_apply_pro.domain.employer_handoff import (
    EmployerBindingApproval,
    EmployerNativeStepApproval,
)
from job_apply_pro.domain.full_application_execution import FullApplicationStepApproval
from job_apply_pro.domain.knowledge import DocumentKind
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.employer_handoff import EmployerReviewError
from job_apply_pro.services.employer_native_execution import EmployerNativeExecutionService
from job_apply_pro.services.full_application import FullApplicationService
from test_application_routing import field, next_button, observation
from test_employer_handoff_service import service_fixture


def fixture(session: Session, tmp_path: Path, *, upload: bool = False) -> tuple[Any, ...]:
    handoffs, _, admission, browser, request = service_fixture(session)
    record = browser.observe.return_value
    control = (
        field(type="file", label="Resume", required=False) if upload else field(required=False)
    )
    seen = observation(
        url=record.observation.url,
        page_type="DOCUMENT_UPLOAD" if upload else "APPLICATION_FORM",
        controls=[control, next_button()],
    ).model_copy(update={"private_context": record.observation.private_context})
    record = record.model_copy(update={"observation": seen})
    browser.get_session.return_value = record
    browser.observe.return_value = record
    handoffs._supervised.get.return_value.portal = PortalKind.COMPANY_CAREERS
    prepared = handoffs.preview_binding("app", admission.id, request)
    binding = handoffs.approve_binding(
        "app",
        prepared.id,
        EmployerBindingApproval(
            expected_revision=1,
            expected_review_fingerprint=prepared.review_fingerprint,
            confirmation_phrase="BIND REVIEWED EMPLOYER JOB",
        ),
    )
    plan = FullApplicationService().assess_observation(PortalKind.COMPANY_CAREERS, seen)
    native = EmployerNativeStepApproval(
        binding_id=binding.id,
        expected_binding_revision=binding.revision,
        document_version_id=binding.context.document_version_id if upload else None,
        document_sha256=binding.context.document_sha256 if upload else None,
        confirmation_phrase="EXECUTE REVIEWED EMPLOYER STEP",
    )
    approval = FullApplicationStepApproval(
        application_id="app",
        run_id=binding.run_id,
        control_key="first" if upload else "next",
        action="REVIEW_DOCUMENT_UPLOAD" if upload else "REVIEW_NAVIGATION",
        review_page_fingerprint=seen.page_fingerprint,
        plan_review_fingerprint=plan.review_fingerprint,
        employer_approval=native,
    )
    knowledge = Mock()
    knowledge.get_version_record.return_value = Mock(
        id=binding.context.document_version_id,
        sha256=binding.context.document_sha256,
        document_id="doc",
        file_name="resume.pdf",
        media_type="application/pdf",
        storage_path=str(tmp_path / "encrypted-document"),
    )
    knowledge.get_document.return_value = Mock(
        profile_id=binding.context.profile_id, archived=False, kind=DocumentKind.RESUME
    )
    path = tmp_path / "resume.pdf"
    path.write_bytes(b"Synthetic test bytes")
    browser.stage_encrypted_upload.return_value = str(path)
    issued: dict[str, Any] = {}

    def resume(_session_id: str) -> Any:
        browser.get_session.return_value = record.model_copy(
            update={"state": BrowserSessionState.ACTIVE}
        )
        browser.observe.return_value = browser.get_session.return_value
        return browser.get_session.return_value

    def prepare(_session_id: str, action: Any, authority: Any) -> object:
        issued["authority"] = authority
        issued["scope"] = authority.validate_runtime_operation(
            browser.get_session.return_value, action
        )
        return object()

    def execute(_session_id: str, action: Any, _permit: object) -> BrowserActionResult:
        assert (
            issued["authority"].validate_runtime_operation(browser.get_session.return_value, action)
            == issued["scope"]
        )
        return BrowserActionResult(
            id=str(uuid4()),
            session_id=record.id,
            sequence=1,
            action=action,
            verified=True,
            attempts=1,
            observation=seen,
            error=None,
            created_at=utc_now(),
        )

    browser.resume.side_effect = resume
    browser.prepare_operation.side_effect = prepare
    browser.execute_permitted_action.side_effect = execute
    handoffs.continue_after_native_navigation = Mock(
        return_value=binding.model_copy(update={"revision": 3})
    )
    executor = EmployerNativeExecutionService(handoffs, browser, knowledge, handoffs._supervised)
    return executor, approval, handoffs, browser, knowledge, issued


@pytest.mark.parametrize("upload", [False, True])
def test_native_executor_uses_current_binding_two_validations_and_cleans_staging(
    session: Session, tmp_path: Path, upload: bool
) -> None:
    service, approval, handoffs, browser, _, issued = fixture(session, tmp_path, upload=upload)
    result = service.execute(approval)
    assert result.operation_verified and result.native_execution is not None
    assert result.native_execution.browser_action_id
    assert issued["scope"].employer_binding_revision == 2
    assert result.capture_required
    assert "resume.pdf" not in result.model_dump_json()
    browser.execute_action.assert_not_called()
    browser.clear_staged_uploads.assert_called_once()
    browser.takeover.assert_called_once()
    if upload:
        handoffs.continue_after_native_navigation.assert_not_called()
    else:
        assert result.continuation_binding.revision == 3


@pytest.mark.parametrize(
    "change",
    [
        "binding",
        "application",
        "run",
        "plan",
        "page",
        "control",
        "document",
        "hash",
        "archived",
        "wrong_kind",
        "wrong_accept",
    ],
)
def test_native_executor_rejects_stale_or_mismatched_approval_before_dispatch(
    session: Session, tmp_path: Path, change: str
) -> None:
    service, approval, _handoffs, browser, knowledge, _ = fixture(session, tmp_path, upload=True)
    if change in {"binding", "document", "hash"}:
        key = {
            "binding": "expected_binding_revision",
            "document": "document_version_id",
            "hash": "document_sha256",
        }[change]
        approval = approval.model_copy(
            update={
                "employer_approval": approval.employer_approval.model_copy(
                    update={key: 99 if change == "binding" else "f" * 64}
                )
            }
        )
    elif change in {"application", "run", "plan", "page", "control"}:
        key = {
            "application": "application_id",
            "run": "run_id",
            "plan": "plan_review_fingerprint",
            "page": "review_page_fingerprint",
            "control": "control_key",
        }[change]
        approval = approval.model_copy(update={key: "other"})
    elif change == "archived":
        knowledge.get_document.return_value.archived = True
    elif change == "wrong_kind":
        knowledge.get_document.return_value.kind = DocumentKind.COVER_LETTER
    else:
        current = browser.observe.return_value
        control = current.observation.controls[0].model_copy(update={"accept": "image/png"})
        current = current.model_copy(
            update={
                "observation": current.observation.model_copy(
                    update={"controls": [control, *current.observation.controls[1:]]}
                )
            }
        )
        browser.observe.return_value = current
    with pytest.raises(EmployerReviewError):
        service.execute(approval)
    browser.execute_permitted_action.assert_not_called()


def test_native_next_reports_rebind_hold_without_claiming_unverified_progress(
    session: Session, tmp_path: Path
) -> None:
    service, approval, handoffs, browser, _, _ = fixture(session, tmp_path)
    handoffs.continue_after_native_navigation.side_effect = EmployerReviewError(
        "fresh binding needed"
    )
    result = service.execute(approval)
    assert result.operation_verified
    assert result.binding_review_required and result.continuation_binding is None
    assert "binding" in result.notice
    browser.takeover.assert_called_once()


def test_native_executor_uncertain_effect_is_not_retried_and_cleans_staging(
    session: Session, tmp_path: Path
) -> None:
    from job_apply_pro.services.browser_runtime import BrowserActionUncertainError

    service, approval, _, browser, _, _ = fixture(session, tmp_path, upload=True)
    browser.execute_permitted_action.side_effect = BrowserActionUncertainError("uncertain")
    with pytest.raises(BrowserActionUncertainError):
        service.execute(approval)
    browser.execute_permitted_action.assert_called_once()
    browser.clear_staged_uploads.assert_called_once()
    browser.takeover.assert_called_once()


def test_native_returned_error_never_counts_as_verified(session: Session, tmp_path: Path) -> None:
    service, approval, handoffs, browser, _, _ = fixture(session, tmp_path)
    original = browser.execute_permitted_action.side_effect
    browser.execute_permitted_action.side_effect = lambda *args: original(*args).model_copy(
        update={"error": "POSTCONDITION_UNVERIFIED"}
    )
    result = service.execute(approval)
    assert not result.operation_verified and not result.native_execution.verified
    handoffs.continue_after_native_navigation.assert_not_called()
