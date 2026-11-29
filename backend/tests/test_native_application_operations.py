import hashlib
from pathlib import Path
from typing import Any

import pytest

from job_apply_pro.browser.native_application_operations import (
    NativeOperationError,
    NativeUploadProof,
    build_navigation_action,
    build_upload_action,
    navigation_proof,
    verify_navigation,
)
from job_apply_pro.browser.operation_permits import RuntimeOperationPermits
from job_apply_pro.browser.worker_process import BrowserWorker
from job_apply_pro.domain.browser import BrowserObservation
from test_application_routing import field, next_button, observation
from test_browser_operation_permits import fixture
from test_opaque_target_runtime import admission, begin, server


def test_navigation_requires_ready_exact_control_and_real_stage_structure_change() -> None:
    before = observation(
        url="https://careers.example.com/apply",
        page_type="APPLICATION_FORM",
        controls=[field(required=False), next_button()],
    )
    action = build_navigation_action(before, "next")
    assert action.kind.value == "CLICK"
    proof = navigation_proof(before)
    after = before.model_copy(update={"page_fingerprint": "different"})
    assert not verify_navigation(proof, after)
    assert not verify_navigation(proof, after.model_copy(update={"page_type": "CONFIRMATION"}))
    assert not verify_navigation(
        proof, after.model_copy(update={"origin": "https://other.example.com"})
    )
    for blocked in [
        before.model_copy(update={"validation_errors": ["required"]}),
        before.model_copy(update={"modals": ["login"]}),
        before.model_copy(update={"page_type": "SUBMISSION_REVIEW"}),
        observation(
            url=before.url,
            page_type=before.page_type,
            controls=[field(required=False, legal_attestation=True), next_button()],
        ),
        observation(url=before.url, page_type=before.page_type, controls=[field(), next_button()]),
    ]:
        with pytest.raises(ValueError):
            build_navigation_action(blocked, "next")


def test_native_upload_checks_exact_file_metadata_and_refuses_empty_or_oversized_bytes(
    tmp_path: Path,
) -> None:
    from pydantic import ValidationError

    from job_apply_pro.domain.browser import SemanticLocator

    proof = NativeUploadProof(name="resume.pdf", size=4, sha256="a" * 64)
    locator = SemanticLocator(strategy="LABEL", value="Resume")
    with pytest.raises(NativeOperationError):
        build_upload_action(locator, tmp_path / "other.pdf", proof)
    with pytest.raises(ValidationError):
        NativeUploadProof(name="resume.pdf", size=0, sha256="a" * 64)
    with pytest.raises(ValidationError):
        NativeUploadProof(name="resume.pdf", size=26 * 1024 * 1024, sha256="a" * 64)


def test_private_native_upload_then_next_verifies_exact_bytes_and_stage(tmp_path: Path) -> None:
    worker = BrowserWorker()
    content = b"%PDF-1.4 local synthetic resume fixture"
    path = tmp_path / "resume.pdf"
    path.write_bytes(content)
    state: dict[str, Any] = {
        "body": """
      <h1>Upload documents</h1>
      <label>Resume<input type="file" required></label>
      <button type="button" onclick="next()">Continue</button>
      <script>function next() {
        history.pushState({}, '', '/questions?private=fixture');
        document.body.innerHTML = `<h1>Application questions</h1>
          <label>Preferred schedule<textarea></textarea></label>
          <button type="button">Next</button>`;
      }</script>
    """
    }
    source_state: dict[str, Any] = {}
    try:
        with server(state) as target, server(source_state) as source:
            source_state["body"] = f'<a href="{target}/apply?job=42">Apply</a>'
            seen = begin(worker, tmp_path, source)
            seen = BrowserObservation.model_validate(
                worker.start_target_session(admission(seen, tmp_path))
            )
            snapshot, _, authority = fixture()
            snapshot = snapshot.model_copy(
                update={
                    "id": "target",
                    "profile_name": "target-profile",
                    "observation": seen,
                    "allowed_origins": [target],
                    "current_url": seen.url,
                }
            )
            scope = authority.validate_runtime_operation.return_value
            file_control = next(c for c in seen.controls if c.kind.value == "FILE_UPLOAD")
            assert file_control.locator is not None
            authority.validate_runtime_operation.return_value = scope.model_copy(
                update={
                    "control_key": file_control.control_key,
                    "employer_binding_id": "fixture-binding",
                    "employer_binding_revision": 2,
                }
            )
            proof = NativeUploadProof(
                name=path.name, size=len(content), sha256=hashlib.sha256(content).hexdigest()
            )
            action = build_upload_action(file_control.locator, path, proof)
            permits = RuntimeOperationPermits()
            permit = permits.issue(snapshot, action, authority)
            operation = permits.consume(permit, snapshot, action)
            result = worker.execute_permitted(
                "target", action.model_dump(mode="json"), operation.model_dump(mode="json")
            )
            assert result["verified"] is True
            seen = BrowserObservation.model_validate(result["observation"])
            assert "job=42" not in seen.model_dump_json()
            next_control = next(c for c in seen.controls if (c.label or c.text) == "Continue")
            action = build_navigation_action(seen, next_control.control_key)
            snapshot = snapshot.model_copy(update={"observation": seen})
            authority.validate_runtime_operation.return_value = (
                authority.validate_runtime_operation.return_value.model_copy(
                    update={"control_key": next_control.control_key}
                )
            )
            permit = permits.issue(snapshot, action, authority)
            operation = permits.consume(permit, snapshot, action)
            result = worker.execute_permitted(
                "target", action.model_dump(mode="json"), operation.model_dump(mode="json")
            )
            assert result["verified"] is True
            after = BrowserObservation.model_validate(result["observation"])
            assert after.url == target + "/questions"
            assert "private=fixture" not in after.model_dump_json()
            assert after.private_context is not None and seen.private_context is not None
            assert (
                after.private_context.current_url_fingerprint
                != seen.private_context.current_url_fingerprint
            )
    finally:
        worker.close()
