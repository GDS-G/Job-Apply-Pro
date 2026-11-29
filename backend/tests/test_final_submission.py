"""Offline exact final-review, no-repeat and receipt tests. No live sites or accounts."""

from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from job_apply_pro.browser.native_final_submission import (
    build_final_action,
    final_proof,
    submission_evidence,
    validate_final_action,
)
from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserActionResult,
    BrowserControlKind,
    BrowserObservation,
    BrowserObservedControl,
    BrowserSessionState,
    BrowserStructuredJobPosting,
    LocatorStrategy,
    SemanticLocator,
)
from job_apply_pro.domain.final_submission import (
    FinalSubmissionApproval,
    FinalSubmissionPreview,
    FinalSubmissionRequest,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.final_submission import FinalSubmissionService, _FinalAuthority
from job_apply_pro.storage.final_submission_models import FinalSubmissionReceiptRow
from job_apply_pro.storage.final_submission_repository import (
    FinalSubmissionRepository,
    require_runtime_mutation,
)
from test_application_authority_service import setup
from test_job_readiness import Fixture


def fixture(
    session: Session, tmp_path: Path, *, enabled: bool = True
) -> tuple[FinalSubmissionService, Fixture, FinalSubmissionRequest, Mock, BrowserObservation]:
    authority, f, command, browser, _supervised = setup(session, tmp_path)
    source = f.service.snapshot(f.application_id).source
    assert source
    before = browser.observe.return_value
    from job_apply_pro.storage.models import DocumentVersionRow

    version = session.get(DocumentVersionRow, f.version_id)
    assert version
    submit = BrowserObservedControl(
        index=0,
        control_key="submit",
        kind=BrowserControlKind.BUTTON,
        tag="button",
        input_type="submit",
        label="Submit application",
        text="Submit application",
        visible=True,
        locator=SemanticLocator(
            strategy=LocatorStrategy.ROLE, value="button", name="Submit application"
        ),
    )
    observation = before.observation.model_copy(
        update={
            "page_type": "SUBMISSION_REVIEW",
            "visible_text": "Review application\nEmail\nfixture@example.com\n" + version.file_name,
            "controls": [submit],
            "validation_errors": [],
            "modals": [],
            "structured_job_postings": [
                BrowserStructuredJobPosting(
                    employer=source.employer,
                    title=source.title,
                    identifier=source.posting_id,
                    description="Synthetic reviewed job",
                    source_url=source.source_url,
                )
            ],
        }
    )
    before = before.model_copy(update={"observation": observation})
    browser.observe.return_value = before
    browser.get_session.return_value = before
    repo = FinalSubmissionRepository(authority.sessions, f.cipher)
    service = FinalSubmissionService(authority, repo, enabled=enabled)
    request = FinalSubmissionRequest.model_validate(command.model_dump())
    return service, f, request, browser, observation


def approve(preview: FinalSubmissionPreview) -> FinalSubmissionApproval:
    return FinalSubmissionApproval(
        **preview.request.model_dump(),
        expected_review_fingerprint=preview.review_fingerprint,
        confirmation_phrase="SUBMIT THIS EXACT APPLICATION",
    )


def confirmation(before: BrowserObservation) -> BrowserObservation:
    return before.model_copy(
        update={
            "page_type": "APPLICATION_CONFIRMED",
            "page_fingerprint": "f" * 32,
            "controls": [],
            "visible_text": (
                "Your application has been submitted.\nApplication reference: RECEIPT-12345"
            ),
            "observed_at": utc_now(),
        }
    )


def bind_result(
    service: FinalSubmissionService,
    browser: Mock,
    before: BrowserObservation,
    *,
    verified: bool = True,
) -> None:
    def execute(session_id: str, action: BrowserAction, permit: Any) -> BrowserActionResult:
        after = confirmation(before).model_copy(update={"observed_at": utc_now()})
        return BrowserActionResult(
            id=str(uuid4()),
            session_id=session_id,
            sequence=1,
            action=action,
            verified=verified,
            attempts=1,
            observation=after,
            error=None if verified else "Unproven",
            created_at=utc_now() - timedelta(milliseconds=1),
        )

    browser.execute_permitted_action.side_effect = execute

    def consume(result: BrowserActionResult) -> SimpleNamespace:
        from job_apply_pro.browser.native_final_submission import NativeFinalProof

        assert result.action.verification.value is not None
        proof = NativeFinalProof.model_validate_json(result.action.verification.value)
        receipt = service.repository.get(proof.operation_id)
        return SimpleNamespace(
            authority=SimpleNamespace(
                operation_id=proof.operation_id,
                purpose="FINAL_SUBMISSION",
                source_authority_fingerprint=receipt.preview.review_fingerprint,
            )
        )

    browser.consume_confirmed_operation.side_effect = consume


def test_complete_preview_contains_exact_answers_summary_and_document(
    session: Session, tmp_path: Path
) -> None:
    service, f, request, browser, before = fixture(session, tmp_path)
    preview = service.preview(f.application_id, request)
    assert preview.answers[0].value == "fixture@example.com"
    assert preview.summary_text == before.visible_text
    assert preview.context.document_sha256
    browser.execute_permitted_action.assert_not_called()


@pytest.mark.parametrize(
    "change", ["summary", "identity", "account", "required", "legal", "ambiguous", "challenge"]
)
def test_changed_or_unsafe_review_is_denied_without_dispatch(
    session: Session, tmp_path: Path, change: str
) -> None:
    service, f, request, browser, before = fixture(session, tmp_path)
    changes = {
        "summary": {"visible_text": "Email other@example.com"},
        "identity": {"structured_job_postings": []},
        "account": {"authority_context": None},
        "required": {
            "controls": [
                *before.controls,
                BrowserObservedControl(
                    index=1,
                    control_key="hidden",
                    kind=BrowserControlKind.TEXT,
                    tag="input",
                    label="Required hidden field",
                    required=True,
                    visible=False,
                ),
            ]
        },
        "legal": {"visible_text": before.visible_text + "\nBy submitting I agree to the contract"},
        "ambiguous": {"controls": [*before.controls, before.controls[0]]},
        "challenge": {"page_type": "CAPTCHA"},
    }[change]
    browser.observe.return_value = browser.observe.return_value.model_copy(
        update={"observation": before.model_copy(update=cast(dict[str, Any], changes))}
    )
    with pytest.raises(ValueError):
        service.preview(f.application_id, request)
    browser.resume.assert_not_called()
    assert not service.repository.list_for_application(f.application_id)


def test_disabled_submission_never_admits_or_dispatches(session: Session, tmp_path: Path) -> None:
    service, f, request, browser, _ = fixture(session, tmp_path, enabled=False)
    preview = service.preview(f.application_id, request)
    with pytest.raises(ValueError, match="disabled"):
        service.submit(f.application_id, approve(preview))
    assert not service.repository.list_for_application(f.application_id)
    browser.resume.assert_not_called()


@pytest.mark.parametrize("outcome", ["confirmed", "unverified", "exception"])
def test_admission_precedes_dispatch_and_permanently_blocks_reapproval(
    session: Session, tmp_path: Path, outcome: str
) -> None:
    service, f, request, browser, before = fixture(session, tmp_path)
    preview = service.preview(f.application_id, request)
    bind_result(service, browser, before, verified=outcome == "confirmed")

    def resume(_: str) -> None:
        receipts = service.repository.list_for_application(f.application_id)
        assert len(receipts) == 1 and receipts[0].status == "DISPATCHING"
        if outcome == "exception":
            raise RuntimeError("Synthetic dispatch interruption")

    browser.resume.side_effect = resume
    result = service.submit(f.application_id, approve(preview))
    assert result.status == ("CONFIRMED" if outcome == "confirmed" else "UNCERTAIN")
    with pytest.raises(ValueError):
        service.submit(f.application_id, approve(preview))
    assert browser.resume.call_count == 1
    row = session.get(FinalSubmissionReceiptRow, result.receipt_id)
    assert row and "fixture@example.com" not in row.encrypted_payload
    with pytest.raises(ValueError):
        require_runtime_mutation(session, f.cipher, preview.context.workflow_id)


@pytest.mark.parametrize(
    "mutation",
    ["bare", "same_page", "wrong_identity", "wrong_account", "two_receipts", "validation"],
)
def test_confirmation_requires_exact_unique_receipt_and_context(
    session: Session, tmp_path: Path, mutation: str
) -> None:
    service, f, request, _, before = fixture(session, tmp_path)
    preview = service.preview(f.application_id, request)
    after = confirmation(before)
    assert after.authority_context is not None
    changes = {
        "bare": {"visible_text": "Thank you"},
        "same_page": {"page_fingerprint": before.page_fingerprint},
        "wrong_identity": {"structured_job_postings": []},
        "wrong_account": {
            "authority_context": after.authority_context.model_copy(
                update={"account_context_fingerprint": "a" * 64}
            )
        },
        "two_receipts": {
            "visible_text": after.visible_text + "\nApplication receipt: SECOND-12345"
        },
        "validation": {"validation_errors": ["Missing required field"]},
    }[mutation]
    assert (
        submission_evidence(
            final_proof(preview, str(uuid4())),
            after.model_copy(update=cast(dict[str, Any], changes)),
        )
        is None
    )


def test_runtime_final_authority_rechecks_persisted_receipt_and_current_review(
    session: Session, tmp_path: Path
) -> None:
    service, f, request, browser, _ = fixture(session, tmp_path)
    preview = service.preview(f.application_id, request)
    receipt = service.repository.admit(preview, approve(preview), utc_now())
    authority = _FinalAuthority(service, receipt)
    observed = browser.observe.return_value.model_copy(update={"state": BrowserSessionState.ACTIVE})
    action = build_final_action(preview, receipt.id)
    scope = authority.validate_runtime_operation(observed, action)
    assert scope.purpose == "FINAL_SUBMISSION" and scope.operation_id == receipt.id
    require_runtime_mutation(session, f.cipher, preview.context.workflow_id, receipt.id)
    with pytest.raises(ValueError):
        authority.validate_runtime_operation(
            observed, action.model_copy(update={"intended_result": "Different"})
        )
    with pytest.raises(ValueError):
        require_runtime_mutation(session, f.cipher, preview.context.workflow_id, str(uuid4()))


def test_preview_and_approval_payload_mutation_is_rejected(
    session: Session, tmp_path: Path
) -> None:
    service, f, request, _, _ = fixture(session, tmp_path)
    preview = service.preview(f.application_id, request)
    with pytest.raises(ValidationError):
        type(preview).model_validate(preview.model_dump() | {"summary_text": "Changed"})
    altered = approve(preview).model_copy(update={"answer_ids": ("another",)})
    with pytest.raises(ValueError):
        service.repository.admit(preview, altered, utc_now())


def test_worker_rejects_wrong_identity_or_standard_permission(
    session: Session, tmp_path: Path
) -> None:
    service, f, request, _, before = fixture(session, tmp_path)
    preview = service.preview(f.application_id, request)
    action = build_final_action(preview, str(uuid4()))
    validate_final_action(action, before, "submit")
    with pytest.raises(ValueError):
        validate_final_action(
            action.model_copy(update={"permission": "STANDARD"}), before, "submit"
        )


def test_read_only_reconciliation_never_redispatches(session: Session, tmp_path: Path) -> None:
    service, f, request, browser, before = fixture(session, tmp_path)
    preview = service.preview(f.application_id, request)
    bind_result(service, browser, before, verified=False)
    result = service.submit(f.application_id, approve(preview))
    receipt = service.repository.get(result.receipt_id)
    action = build_final_action(preview, receipt.id)
    redacted = action.model_copy(
        update={"verification": action.verification.model_copy(update={"value": None})}
    )
    assert result.browser_action_id is not None
    browser.list_actions.return_value = [
        BrowserActionResult(
            id=result.browser_action_id,
            session_id=preview.context.browser_session_id,
            sequence=1,
            action=redacted,
            verified=False,
            attempts=1,
            error="Unproven",
            observation=before,
            created_at=receipt.events[0].occurred_at + timedelta(microseconds=1),
        )
    ]
    browser.observe.return_value = browser.observe.return_value.model_copy(
        update={"observation": confirmation(before)}
    )
    reconciled = service.reconcile(f.application_id, receipt.id)
    assert reconciled.status == "CONFIRMED"
    assert browser.execute_permitted_action.call_count == 1
    assert browser.resume.call_count == 1
    assert service.reconcile(f.application_id, receipt.id) == reconciled
