"""Whole source-readiness grant drives exact native fields, resume and Next in fixtures."""

from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from job_apply_pro.browser.native_application_operations import (
    NativeNavigationProof,
    NativeUploadProof,
    verify_navigation,
)
from job_apply_pro.browser.operation_permits import RuntimeOperationPermits
from job_apply_pro.domain.application_authorization import ApplicationAuthorityApproval
from job_apply_pro.domain.browser import (
    BrowserActionResult,
    BrowserObservedControl,
    BrowserSessionState,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.application_coordinator import ApplicationCoordinator
from job_apply_pro.services.application_field_driver import ApplicationFieldDriver
from job_apply_pro.services.field_bindings import ApplicationFieldBindingService
from job_apply_pro.storage.field_binding_repository import ApplicationFieldBindingRepository
from test_application_authority_service import setup
from test_application_authorization import request as grant_request
from test_application_routing import field, next_button


def fixture(session: Session, tmp_path: Path) -> tuple[Any, ...]:
    service, f, command, runtime, _ = setup(session, tmp_path)
    original = runtime.observe.return_value
    observed = original.observation
    controls = [
        BrowserObservedControl.model_validate(value)
        for value in [
            field(
                control_key="email",
                label="Email",
                type="email",
                native_required=True,
                will_validate=True,
            ),
            field(
                index=2,
                control_key="resume",
                label="Resume",
                type="file",
                native_required=True,
                will_validate=True,
                accept=".txt",
            ),
            next_button(index=3),
        ]
    ]
    runtime.current = original.model_copy(
        update={"observation": observed.model_copy(update={"controls": controls})}
    )
    runtime.observe.side_effect = lambda _id: runtime.current
    runtime.effects = []
    runtime.pending = {}
    runtime.actions = []
    runtime.permits = RuntimeOperationPermits()

    def resume(_id: str) -> Any:
        runtime.current = runtime.current.model_copy(update={"state": BrowserSessionState.ACTIVE})
        return runtime.current

    def takeover(_id: str) -> Any:
        runtime.current = runtime.current.model_copy(
            update={"state": BrowserSessionState.USER_TAKEOVER}
        )
        return runtime.current

    runtime.resume.side_effect, runtime.takeover.side_effect = resume, takeover
    runtime.prepare_operation.side_effect = lambda _id, action, authority: runtime.permits.issue(
        runtime.current, action, authority
    )
    staged = tmp_path / "staged" / "resume.txt"

    def stage(_id: str, **kwargs: Any) -> str:
        assert kwargs["version_id"] == f.version_id
        staged.parent.mkdir(exist_ok=True)
        staged.write_bytes(f.documents.get_document_content(f.version_id))
        return str(staged)

    runtime.stage_encrypted_upload.side_effect = stage
    runtime.clear_staged_uploads.side_effect = lambda _id: staged.unlink(missing_ok=True)

    def execute(session_id: str, action: Any, permit: Any) -> BrowserActionResult:
        scope = runtime.permits.consume(permit, runtime.current, action)
        before = runtime.current.observation
        runtime.effects.append(action.kind.value)
        changed = before.controls.copy()
        updates: dict[str, object] = {"page_fingerprint": f"{len(runtime.effects):032x}"}
        if action.kind.value == "FILL":
            assert action.value == "fixture@example.com"
            changed[0] = changed[0].model_copy(update={"constraint_satisfied": True})
            updates["controls"] = changed
        elif action.kind.value == "UPLOAD":
            import hashlib

            proof = NativeUploadProof.model_validate_json(action.verification.value)
            assert proof.sha256 == hashlib.sha256(Path(action.file_path).read_bytes()).hexdigest()
            changed[1] = changed[1].model_copy(update={"constraint_satisfied": True})
            updates.update(controls=changed, upload_status=["resume.txt"])
        elif action.kind.value == "CLICK":
            updates.update(
                page_type="SUBMISSION_REVIEW",
                controls=[
                    BrowserObservedControl.model_validate(
                        next_button(control_key="submit", label="Submit application", type="submit")
                    )
                ],
            )
        else:
            raise AssertionError("No final submit or unsupported action is permitted")
        after = before.model_copy(update=updates)
        if action.kind.value == "CLICK":
            assert verify_navigation(
                NativeNavigationProof.model_validate_json(action.verification.value), after
            )
        runtime.current = runtime.current.model_copy(update={"observation": after})
        result = BrowserActionResult(
            id=str(uuid4()),
            session_id=session_id,
            sequence=len(runtime.effects),
            action=action,
            verified=True,
            attempts=1,
            observation=after,
            created_at=utc_now(),
        )

        runtime.pending[result.id] = (result, scope)
        runtime.actions.append(result)
        return result

    def consume(result: BrowserActionResult) -> Any:
        saved, scope = runtime.pending.pop(result.id)
        assert saved == result
        return scope

    runtime.consume_confirmed_operation.side_effect = consume
    runtime.list_actions.side_effect = lambda _id: runtime.actions
    runtime.execute_permitted_action.side_effect = execute
    context = service.preview(f.application_id, command)
    grant = service.approve(
        f.application_id,
        ApplicationAuthorityApproval(**command.model_dump(), authorization=grant_request(context)),
    )
    driver = ApplicationFieldDriver(
        service,
        f.knowledge,
        ApplicationFieldBindingService(
            f.knowledge, ApplicationFieldBindingRepository(session), f.cipher
        ),
        enabled=True,
    )
    return service, grant, driver, runtime, staged


def test_one_authorization_fills_uploads_and_advances_to_final_review(
    session: Session, tmp_path: Path
) -> None:
    service, grant, driver, runtime, staged = fixture(session, tmp_path)
    report = ApplicationCoordinator(service.repository, driver).run(grant.id, 1)
    assert report.verified_steps == 3, report
    assert report.reason == "FINAL_REVIEW", report
    assert runtime.effects == ["FILL", "UPLOAD", "CLICK"]
    assert not staged.exists()
    assert all(item.state == "VERIFIED" for item in service.repository.list_steps(grant.id))
    assert runtime.current.state is BrowserSessionState.USER_TAKEOVER
    assert report.submitted is False


@pytest.mark.parametrize("change", ["type", "label", "unknown", "legal"])
def test_upload_scope_and_unknown_questions_hold_before_upload(
    session: Session, tmp_path: Path, change: str
) -> None:
    service, grant, driver, runtime, staged = fixture(session, tmp_path)
    observed = runtime.current.observation
    controls = observed.controls.copy()
    if change in {"type", "label"}:
        controls[1] = controls[1].model_copy(
            update={"accept": ".pdf"} if change == "type" else {"label": "Cover letter"}
        )
    else:
        controls.append(
            BrowserObservedControl.model_validate(
                field(
                    index=4,
                    control_key="other",
                    label="Unreviewed question",
                    required=True,
                    legal_attestation=change == "legal",
                )
            )
        )
    runtime.current = runtime.current.model_copy(
        update={"observation": observed.model_copy(update={"controls": controls})}
    )
    result = ApplicationCoordinator(service.repository, driver).run(grant.id, 1)
    assert "UPLOAD" not in runtime.effects and "CLICK" not in runtime.effects
    assert result.status == "REVIEW_REQUIRED"
    assert not staged.exists()
