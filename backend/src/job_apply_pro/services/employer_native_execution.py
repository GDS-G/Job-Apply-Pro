"""One explicitly reviewed employer upload/Next. Never final submit or generated approval."""

import hashlib
import json
import re
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from job_apply_pro.browser.native_application_operations import (
    NativeOperationError,
    NativeUploadProof,
    build_navigation_action,
    build_upload_action,
)
from job_apply_pro.browser.operation_permits import RuntimeOperationScope, action_fingerprint
from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserObservedControl,
    BrowserSessionSnapshot,
    BrowserSessionState,
)
from job_apply_pro.domain.employer_handoff import EmployerDestinationBinding, EmployerNativeEffect
from job_apply_pro.domain.full_application_execution import (
    FullApplicationStepApproval,
    FullApplicationStepResult,
)
from job_apply_pro.domain.knowledge import CandidateDocumentVersionRecord, DocumentKind
from job_apply_pro.services.browser_runtime import BrowserPolicyError, BrowserRuntimeService
from job_apply_pro.services.employer_handoff import (
    EmployerHandoffService,
    EmployerReviewError,
    EmployerRunProtocol,
)
from job_apply_pro.services.full_application import FullApplicationService
from job_apply_pro.storage.repository_contracts import CandidateKnowledgeRepositoryProtocol


class _NativeAuthority:
    def __init__(
        self,
        owner: "EmployerNativeExecutionService",
        approval: FullApplicationStepApproval,
        binding: EmployerDestinationBinding,
        action: BrowserAction,
    ) -> None:
        self.owner, self.approval, self.binding = owner, approval, binding
        self.action_fingerprint = action_fingerprint(action)
        encoded = json.dumps(
            approval.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        )
        self.operation_id = str(uuid5(NAMESPACE_URL, "employer-native-step:" + encoded))

    def validate_runtime_operation(
        self, session: BrowserSessionSnapshot, action: BrowserAction
    ) -> RuntimeOperationScope:
        binding, control = self.owner.validate_step(self.approval, session)
        if binding != self.binding or action_fingerprint(action) != self.action_fingerprint:
            raise EmployerReviewError("The exact approved employer operation changed")
        if self.approval.action == "REVIEW_DOCUMENT_UPLOAD":
            version = self.owner.validate_document(binding, self.approval, control)
            proof = NativeUploadProof.model_validate_json(action.verification.value or "")
            if proof.name != version.file_name or proof.sha256 != version.sha256:
                raise EmployerReviewError(
                    "Upload proof does not match the immutable reviewed document"
                )
        return RuntimeOperationScope(
            operation_id=self.operation_id,
            application_id=binding.context.application_id,
            run_id=binding.run_id,
            control_key=self.approval.control_key,
            source_authority_fingerprint=hashlib.sha256(
                binding.context.model_dump_json().encode()
            ).hexdigest(),
            employer_binding_id=binding.id,
            employer_binding_revision=binding.revision,
        )


class EmployerNativeExecutionService:
    def __init__(
        self,
        handoffs: EmployerHandoffService,
        browser: BrowserRuntimeService,
        knowledge: CandidateKnowledgeRepositoryProtocol,
        supervised: EmployerRunProtocol,
    ) -> None:
        self._handoffs, self._browser, self._knowledge, self._supervised = (
            handoffs,
            browser,
            knowledge,
            supervised,
        )

    def validate_step(
        self, approval: FullApplicationStepApproval, session: BrowserSessionSnapshot
    ) -> tuple[EmployerDestinationBinding, BrowserObservedControl]:
        native = approval.employer_approval
        if native is None or approval.action not in {"REVIEW_DOCUMENT_UPLOAD", "REVIEW_NAVIGATION"}:
            raise EmployerReviewError(
                "An exact native employer upload or Next approval is required"
            )
        binding = self._handoffs.validate_operation_binding(
            native.binding_id, native.expected_binding_revision, session
        )
        if (
            binding.context.application_id != approval.application_id
            or binding.run_id != approval.run_id
        ):
            raise EmployerReviewError("Native employer step belongs to another application or run")
        observed = session.observation
        if observed is None or observed.page_fingerprint != approval.review_page_fingerprint:
            raise EmployerReviewError("Native employer page changed after review")
        run = self._supervised.get(approval.run_id)
        plan = FullApplicationService().assess_observation(run.portal, observed)
        candidates = [c for c in plan.controls if c.control_key == approval.control_key]
        controls = [c for c in observed.controls if c.control_key == approval.control_key]
        if (
            not plan.supported
            or plan.review_fingerprint != approval.plan_review_fingerprint
            or len(candidates) != 1
            or len(controls) != 1
            or candidates[0].action.value != approval.action
            or (approval.action == "REVIEW_NAVIGATION" and not plan.ready_to_advance)
        ):
            raise EmployerReviewError("The exact employer form plan or action changed")
        return binding, controls[0]

    def validate_document(
        self,
        binding: EmployerDestinationBinding,
        approval: FullApplicationStepApproval,
        control: BrowserObservedControl,
    ) -> CandidateDocumentVersionRecord:
        native = approval.employer_approval
        assert native is not None
        if (
            native.document_version_id != binding.context.document_version_id
            or native.document_sha256 != binding.context.document_sha256
        ):
            raise EmployerReviewError(
                "Approve the exact selected immutable document for this upload"
            )
        version = self._knowledge.get_version_record(binding.context.document_version_id)
        document = self._knowledge.get_document(version.document_id) if version else None
        if (
            version is None
            or document is None
            or document.archived
            or document.profile_id != binding.context.profile_id
            or version.sha256 != binding.context.document_sha256
        ):
            raise EmployerReviewError("The exact reviewed application document is unavailable")
        label = (control.label or control.group_label or control.field_name).strip().casefold()
        pattern = {
            DocumentKind.RESUME: r"(?:resume|résumé|cv|curriculum vitae)",
            DocumentKind.COVER_LETTER: r"cover letter",
        }.get(document.kind)
        suffix = Path(version.file_name).suffix.casefold()
        accepted = {item.strip().casefold() for item in control.accept.split(",") if item.strip()}
        if (
            pattern is None
            or not re.search(pattern, label)
            or suffix not in {".pdf", ".doc", ".docx"}
            or Path(version.file_name).name != version.file_name
            or (
                accepted
                and suffix not in accepted
                and version.media_type.casefold() not in accepted
            )
        ):
            raise EmployerReviewError(
                "The reviewed document does not match this native upload control"
            )
        return version

    def execute(self, approval: FullApplicationStepApproval) -> FullApplicationStepResult:
        native = approval.employer_approval
        if native is None:
            raise EmployerReviewError("Native employer step approval is required")
        run = self._supervised.get(approval.run_id)
        session = self._browser.get_session(run.browser_session_id)
        if session.state is not BrowserSessionState.USER_TAKEOVER:
            raise EmployerReviewError("Review the native employer step in user takeover first")
        session = self._browser.observe(session.id)
        binding, control = self.validate_step(approval, session)
        version = (
            self.validate_document(binding, approval, control)
            if approval.action == "REVIEW_DOCUMENT_UPLOAD"
            else None
        )
        if version is None and (
            native.document_version_id is not None or native.document_sha256 is not None
        ):
            raise EmployerReviewError("Navigation approval cannot carry an upload document")
        assert session.observation is not None
        continuation = None
        binding_review_required = False
        try:
            self._browser.resume(session.id)
            if version is not None:
                path = Path(
                    self._browser.stage_encrypted_upload(
                        session.id,
                        version_id=version.id,
                        encrypted_path=version.storage_path,
                        file_name=version.file_name,
                        expected_sha256=version.sha256,
                    )
                )
                assert control.locator is not None
                action = build_upload_action(
                    control.locator,
                    path,
                    NativeUploadProof(
                        name=version.file_name, sha256=version.sha256, size=path.stat().st_size
                    ),
                )
            else:
                action = build_navigation_action(session.observation, control.control_key)
            authority = _NativeAuthority(self, approval, binding, action)
            permit = self._browser.prepare_operation(session.id, action, authority)
            result = self._browser.execute_permitted_action(session.id, action, permit)
            verified = result.verified and result.error is None and result.session_id == session.id
            if verified and approval.action == "REVIEW_NAVIGATION":
                try:
                    continuation = self._handoffs.continue_after_native_navigation(binding, result)
                except (EmployerReviewError, BrowserPolicyError):
                    binding_review_required = True
            return FullApplicationStepResult(
                application_id=approval.application_id,
                run_id=approval.run_id,
                control_key=approval.control_key,
                action=approval.action,
                native_execution=EmployerNativeEffect(
                    browser_action_id=result.id,
                    browser_session_id=session.id,
                    action_kind="UPLOAD" if version is not None else "CLICK",
                    verification_kind="FILE_INPUT_SHA256"
                    if version is not None
                    else "APPLICATION_STAGE_ADVANCED",
                    control_key=control.control_key,
                    before_fingerprint=approval.review_page_fingerprint,
                    after_fingerprint=result.observation.page_fingerprint,
                    verified=verified,
                    error=result.error,
                ),
                operation_verified=verified,
                continuation_binding=continuation,
                binding_review_required=binding_review_required,
                notice="Capture the page and review its destination binding before continuing."
                if binding_review_required
                else (
                    "Exact document bytes were attached to the reviewed file input. "
                    "Capture the page before continuing."
                    if version is not None
                    else "Capture the current page and review a new plan before another step."
                ),
            )
        except NativeOperationError as error:
            raise EmployerReviewError(str(error)) from None
        finally:
            self._browser.clear_staged_uploads(session.id)
            current = self._browser.get_session(session.id)
            if current.state is BrowserSessionState.ACTIVE:
                self._browser.takeover(session.id)
