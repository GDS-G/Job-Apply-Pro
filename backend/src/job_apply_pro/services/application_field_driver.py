"""Deterministic reviewed-answer driver for the bounded application coordinator."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from job_apply_pro.browser.native_application_operations import (
    NativeUploadProof,
    build_navigation_action,
    build_upload_action,
)
from job_apply_pro.browser.operation_permits import (
    RuntimeOperationScope,
    action_fingerprint,
    require_exact_control,
)
from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorization,
    ApplicationStepPlan,
    ApplicationStepReceipt,
    ApprovedAnswerPin,
    authority_fingerprint,
)
from job_apply_pro.domain.application_routing import FullApplicationAction
from job_apply_pro.domain.applications import (
    ApplicationFieldBindingPreviewRequest,
    FieldAutomationPermission,
)
from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserActionResult,
    BrowserObservedControl,
    BrowserSessionSnapshot,
)
from job_apply_pro.domain.portals import SupervisedPortalRunSnapshot
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.application_authority import ApplicationAuthorityService
from job_apply_pro.services.application_continuation import continue_native_navigation
from job_apply_pro.services.application_coordinator import (
    ApplicationCapture,
    ApplicationEffectEvidence,
)
from job_apply_pro.services.application_observation import (
    has_attestation_control,
    is_exact_unique_control,
)
from job_apply_pro.services.field_bindings import ApplicationFieldBindingService
from job_apply_pro.services.field_execution import ApplicationFieldExecutionService
from job_apply_pro.services.full_application import FullApplicationService
from job_apply_pro.storage.repository_contracts import CandidateKnowledgeRepositoryProtocol

_LABELS = {
    "email": {"email", "email address", "e-mail", "e-mail address"},
    "full_name": {"full name"},
    "first_name": {"first name", "given name"},
    "last_name": {"last name", "surname", "family name"},
    "phone": {"phone", "phone number", "telephone", "telephone number"},
    "address": {"address", "street address"},
    "city": {"city"},
    "state": {"state", "province"},
    "postal_code": {"postal code", "zip code"},
    "country": {"country"},
}
_SECRET = re.compile(
    r"\b(?:password|passphrase|social security|ssn|taxpayer|security code|card number|bank account|"
    r"routing number|recovery code|api key|private key)\b",
    re.I,
)


def exact_answer_match(pin: ApprovedAnswerPin, control: BrowserObservedControl) -> bool:
    label = " ".join((control.label or control.group_label or "").casefold().split())
    if (
        not label
        or _SECRET.search(label)
        or _SECRET.search(pin.canonical_field.replace("_", " ").replace(".", " "))
    ):
        return False
    if authority_fingerprint({"question": label}) == pin.question_fingerprint:
        return True
    canonical = pin.canonical_field.casefold()
    if canonical.startswith("contact."):
        canonical = canonical.removeprefix("contact.")
    return label in _LABELS.get(canonical, set())


class AuthorityProtocol(Protocol):
    def validate_runtime_operation(
        self, session: BrowserSessionSnapshot, action: BrowserAction
    ) -> RuntimeOperationScope: ...


@dataclass(frozen=True)
class SelectedField:
    plan: ApplicationStepPlan
    action: BrowserAction | None


class ApplicationFieldDriver:
    def __init__(
        self,
        service: ApplicationAuthorityService,
        knowledge: CandidateKnowledgeRepositoryProtocol,
        bindings: ApplicationFieldBindingService,
        *,
        enabled: bool,
    ) -> None:
        self.service, self.knowledge, self.bindings, self.enabled = (
            service,
            knowledge,
            bindings,
            enabled,
        )

        self._navigation_result: tuple[str, BrowserActionResult] | None = None

    def _select(
        self,
        grant: ApplicationAuthorization,
        session: BrowserSessionSnapshot,
        run: SupervisedPortalRunSnapshot,
    ) -> SelectedField | str:
        observation = session.observation
        if observation is None:
            return "NOT_READY"
        if observation.page_type == "LOGIN":
            return "LOGIN"
        if observation.page_type in {"MFA", "CAPTCHA", "ASSESSMENT"} or observation.modals:
            return "CHALLENGE"
        if has_attestation_control(observation):
            return "LEGAL_REVIEW"
        plan = FullApplicationService().assess(
            run.portal, observation, approved_origins=run.allowed_origins
        )
        if not plan.supported:
            return "NOT_READY"
        done = {
            receipt.plan.operation_key
            for receipt in self.service.repository.list_steps(grant.id)
            if receipt.state == "VERIFIED"
        }
        exact_run = run.model_copy(update={"page_fingerprint": observation.page_fingerprint})
        unknown = False
        for proposed in plan.controls:
            if proposed.action is not FullApplicationAction.REVIEW_FIELD:
                continue
            controls = [c for c in observation.controls if c.control_key == proposed.control_key]
            if len(controls) != 1 or not is_exact_unique_control(controls[0], observation.controls):
                return "UNSUPPORTED_CONTROL"
            control = controls[0]
            matches = [pin for pin in grant.context.answers if exact_answer_match(pin, control)]
            if len(matches) != 1:
                unknown = True
                continue
            pin = matches[0]
            answer = self.knowledge.get_application_answer(pin.answer_id)
            if answer is None or answer.revision != pin.revision:
                return "NOT_READY"
            field = ApplicationFieldExecutionService._observed_field(exact_run, control)
            preview = self.bindings.preview(
                ApplicationFieldBindingPreviewRequest(
                    application_answer_id=pin.answer_id, observed_field=field
                )
            )
            if (
                not preview.compatible
                or preview.proposed_permission is not FieldAutomationPermission.AUTOFILL_ALLOWED
            ):
                return "UNSUPPORTED_CONTROL"
            operation = ApplicationStepPlan(
                action="FIELD",
                page_fingerprint=observation.page_fingerprint,
                plan_fingerprint=plan.review_fingerprint,
                control_key=control.control_key,
                answer_id=pin.answer_id,
                answer_revision=pin.revision,
                answer_fingerprint=pin.content_fingerprint,
                binding_fingerprint=preview.review_fingerprint,
            )
            if operation.operation_key in done:
                continue
            value = self.service.cipher.decrypt_bytes(
                answer.encrypted_value, context=f"application-answer:{answer.id}:value"
            ).decode()
            action = ApplicationFieldExecutionService._action(control, value)
            require_exact_control(action, observation, control.control_key)
            return SelectedField(operation, action)
        if unknown:
            return "UNKNOWN_QUESTION"
        for proposed in plan.controls:
            if proposed.action is not FullApplicationAction.REVIEW_DOCUMENT_UPLOAD:
                continue
            controls = [c for c in observation.controls if c.control_key == proposed.control_key]
            if len(controls) != 1 or not is_exact_unique_control(controls[0], observation.controls):
                return "UNSUPPORTED_CONTROL"
            label = " ".join(proposed.label.casefold().split())
            if label not in {
                "resume",
                "cv",
                "resume/cv",
                "resume / cv",
                "upload resume",
                "upload cv",
            }:
                return "UNSUPPORTED_CONTROL"
            if not grant.context.document_version_id or not grant.context.document_sha256:
                return "NOT_READY"
            version = self.knowledge.get_version_record(grant.context.document_version_id)
            document = self.knowledge.get_document(version.document_id) if version else None
            accepted = {
                item.strip().casefold() for item in controls[0].accept.split(",") if item.strip()
            }
            if (
                version is None
                or document is None
                or document.archived
                or document.kind.value != "RESUME"
                or document.profile_id != grant.context.profile_id
                or version.sha256 != grant.context.document_sha256
                or Path(version.file_name).name != version.file_name
                or (
                    accepted
                    and Path(version.file_name).suffix.casefold() not in accepted
                    and version.media_type.casefold() not in accepted
                )
            ):
                return "UNSUPPORTED_CONTROL"
            operation = ApplicationStepPlan(
                action="DOCUMENT_UPLOAD",
                page_fingerprint=observation.page_fingerprint,
                plan_fingerprint=plan.review_fingerprint,
                control_key=proposed.control_key,
                document_version_id=grant.context.document_version_id,
                document_sha256=grant.context.document_sha256,
            )
            if operation.operation_key not in done:
                return SelectedField(operation, None)
        if plan.ready_to_advance and plan.navigation_control_key:
            operation = ApplicationStepPlan(
                action="NAVIGATE",
                page_fingerprint=observation.page_fingerprint,
                plan_fingerprint=plan.review_fingerprint,
                control_key=plan.navigation_control_key,
            )
            return SelectedField(
                operation, build_navigation_action(observation, plan.navigation_control_key)
            )
        if plan.final_submission_control_key is not None:
            return "FINAL_REVIEW"
        return "UNSUPPORTED_CONTROL"

    def capture(self, grant: ApplicationAuthorization) -> ApplicationCapture:
        if not self.enabled:
            return ApplicationCapture(context=grant.effective_context, hold="NOT_READY")
        run = self.service.supervised.get(grant.context.run_id)
        session = self.service.browser.observe(grant.context.browser_session_id)
        context = self.service.refresh(grant, observed=session)
        selected = self._select(grant, session, run)
        if isinstance(selected, str):
            return ApplicationCapture.model_validate({"context": context, "hold": selected})
        return ApplicationCapture(context=context, plan=selected.plan)

    def perform(
        self, grant: ApplicationAuthorization, receipt: ApplicationStepReceipt
    ) -> ApplicationEffectEvidence:
        if not self.enabled:
            raise ValueError("Application execution is disabled")
        run = self.service.supervised.get(grant.context.run_id)
        before = self.service.browser.observe(grant.context.browser_session_id)
        selected = self._select(grant, before, run)
        if isinstance(selected, str) or selected.plan != receipt.plan:
            raise ValueError("Exact authorized field plan changed")
        self._navigation_result = None
        resumed = False
        try:
            if before.state.value == "USER_TAKEOVER":
                self.service.browser.resume(before.id)
                resumed = True
            action = selected.action
            if action is None:
                version_id = grant.context.document_version_id
                assert version_id is not None
                version = self.knowledge.get_version_record(version_id)
                if version is None or version.sha256 != grant.context.document_sha256:
                    raise ValueError("The approved immutable document changed")
                staged = Path(
                    self.service.browser.stage_encrypted_upload(
                        before.id,
                        version_id=version.id,
                        encrypted_path=version.storage_path,
                        file_name=version.file_name,
                        expected_sha256=version.sha256,
                    )
                )
                observation = before.observation
                assert observation is not None
                matches = [
                    c for c in observation.controls if c.control_key == receipt.plan.control_key
                ]
                if len(matches) != 1 or matches[0].locator is None:
                    raise ValueError("Exact immutable upload control changed")
                action = build_upload_action(
                    matches[0].locator,
                    staged,
                    NativeUploadProof(
                        name=version.file_name, sha256=version.sha256, size=staged.stat().st_size
                    ),
                )
            authority = _FieldAuthority(self, grant, receipt, action)
            permit = self.service.browser.prepare_operation(before.id, action, authority)
            result = self.service.browser.execute_permitted_action(before.id, action, permit)
        finally:
            try:
                if receipt.plan.action.value == "DOCUMENT_UPLOAD":
                    self.service.browser.clear_staged_uploads(before.id)
            finally:
                if resumed:
                    self.service.browser.takeover(before.id)
        if receipt.plan.action.value == "NAVIGATE":
            self._navigation_result = (receipt.id, result)
        # Exact action evidence is returned; run classification is not a substitute.
        return ApplicationEffectEvidence(
            receipt_id=receipt.id,
            application_id=grant.context.application_id,
            run_id=run.id,
            browser_session_id=before.id,
            operation_key=receipt.plan.operation_key,
            page_fingerprint_before=receipt.plan.page_fingerprint,
            page_fingerprint_after=result.observation.page_fingerprint,
            execution_id=result.id,
            action_fingerprint=action_fingerprint(result.action),
            verified=result.verified and result.session_id == before.id and result.action == action,
            error=result.error,
        )

    def continue_navigation(
        self,
        grant: ApplicationAuthorization,
        receipt: ApplicationStepReceipt,
        evidence: ApplicationEffectEvidence,
    ) -> ApplicationAuthorization:
        pending, self._navigation_result = self._navigation_result, None
        if pending is None or pending[0] != receipt.id:
            raise ValueError("The one-use native navigation result is unavailable")
        return continue_native_navigation(self.service, grant, receipt, pending[1], evidence)


@dataclass(frozen=True)
class _FieldAuthority:
    driver: ApplicationFieldDriver
    grant: ApplicationAuthorization
    receipt: ApplicationStepReceipt
    expected_action: BrowserAction

    def validate_runtime_operation(
        self, session: BrowserSessionSnapshot, action: BrowserAction
    ) -> RuntimeOperationScope:
        service = self.driver.service
        current = service.repository.require_current(self.grant.id, self.grant.revision, utc_now())
        receipt = service.repository.get_step(self.receipt.id)
        if current != self.grant or receipt != self.receipt or receipt.state != "DISPATCHING":
            raise ValueError("Application operation authority changed")
        context = service.refresh(current, observed=session)
        if context != current.effective_context:
            raise ValueError("Application, account, source, document or reviewed answers changed")
        observed_authority = session.observation.authority_context if session.observation else None
        if observed_authority is None or (
            observed_authority.browser_context_id,
            observed_authority.account_context_fingerprint,
            observed_authority.current_url_fingerprint,
            session.id,
            session.workflow_id,
            session.profile_name,
            session.engine.value,
            set(session.allowed_origins),
        ) != (
            context.browser_context_id,
            context.account_context_fingerprint,
            context.current_url_fingerprint,
            context.browser_session_id,
            context.workflow_id,
            context.profile_name,
            context.engine,
            {context.origin},
        ):
            raise ValueError("Observed browser identity differs from the exact application grant")
        run = service.supervised.get(current.context.run_id)
        selected = self.driver._select(current, session, run)
        if (
            isinstance(selected, str)
            or selected.plan != receipt.plan
            or action != self.expected_action
            or (selected.action is not None and selected.action != action)
        ):
            raise ValueError("Exact native application operation changed")
        if selected.action is None:
            proof = NativeUploadProof.model_validate_json(action.verification.value or "")
            version = self.driver.knowledge.get_version_record(context.document_version_id or "")
            if (
                version is None
                or proof.sha256 != context.document_sha256
                or proof.sha256 != version.sha256
                or proof.name != version.file_name
            ):
                raise ValueError("Upload differs from the authorized immutable document")
        if session.observation is None:
            raise ValueError("Current native observation is unavailable")
        require_exact_control(action, session.observation, receipt.plan.control_key)
        return RuntimeOperationScope(
            operation_id=receipt.id,
            application_id=context.application_id,
            run_id=context.run_id,
            control_key=receipt.plan.control_key,
            source_authority_fingerprint=context.fingerprint,
            employer_binding_id=context.destination_binding_id,
            employer_binding_revision=context.destination_binding_revision,
        )
