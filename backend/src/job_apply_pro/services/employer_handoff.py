"""Explicit, source-bound employer admission and destination identity review.

This service grants no field/upload/navigation authority by approving a binding.
Every effect must still carry the exact operation's native approval or a validated
application-level permit and must revalidate this binding immediately before I/O.
"""

from __future__ import annotations

import json
import re
from datetime import timedelta
from typing import Protocol
from uuid import uuid4

from job_apply_pro.browser.native_application_operations import (
    NativeNavigationProof,
    verify_navigation,
)
from job_apply_pro.browser.operation_permits import RuntimeOperationScope, action_fingerprint
from job_apply_pro.domain.browser import (
    BrowserActionKind,
    BrowserActionResult,
    BrowserObservation,
    BrowserSessionSnapshot,
    BrowserSessionState,
    VerificationKind,
)
from job_apply_pro.domain.employer_handoff import (
    EmployerBindingApproval,
    EmployerBindingContinuation,
    EmployerBindingRevocation,
    EmployerDestinationBinding,
    EmployerHandoffAdmission,
    EmployerHandoffApproval,
    EmployerHandoffPreviewRequest,
    EmployerHandoffState,
    EmployerIdentityReviewRequest,
    EmployerJobIdentity,
    EmployerSourceContext,
)
from job_apply_pro.domain.job_readiness import JobReadinessSnapshot
from job_apply_pro.domain.portals import SupervisedPortalRunSnapshot, SupervisedPortalRunState
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.services.application_observation import is_exact_unique_control
from job_apply_pro.services.browser_runtime import BrowserRuntimeService
from job_apply_pro.storage.employer_handoff_repository import EmployerHandoffRepository
from job_apply_pro.storage.repository_contracts import CandidateKnowledgeRepositoryProtocol


class EmployerReviewError(ValueError):
    pass


class ReadinessProtocol(Protocol):
    def snapshot(self, application_id: str) -> JobReadinessSnapshot: ...


class EmployerRunProtocol(Protocol):
    def get(self, run_id: str) -> SupervisedPortalRunSnapshot: ...

    def review_employer_source(self, run_id: str) -> dict[str, object]: ...
    def adopt_employer_target(
        self, session: BrowserSessionSnapshot, *, admission_fingerprint: str
    ) -> SupervisedPortalRunSnapshot: ...


class EmployerHandoffService:
    def __init__(
        self,
        repository: EmployerHandoffRepository,
        readiness: ReadinessProtocol,
        knowledge: CandidateKnowledgeRepositoryProtocol,
        browser: BrowserRuntimeService,
        supervised: EmployerRunProtocol,
        cipher: SensitiveDataCipher,
    ) -> None:
        self._repository = repository
        self._readiness = readiness
        self._knowledge = knowledge
        self._browser = browser
        self._supervised = supervised
        self._cipher = cipher

    def state(self, application_id: str) -> EmployerHandoffState:
        return EmployerHandoffState(
            application_id=application_id,
            admissions=self._repository.list_admissions(application_id),
            bindings=self._repository.list_bindings(application_id),
        )

    def _fingerprint(self, payload: dict[str, object]) -> str:
        return self._cipher.keyed_fingerprint(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(),
            context="employer-review:v1",
        )

    def source_context(self, application_id: str, source_run_id: str) -> EmployerSourceContext:
        current = self._readiness.snapshot(application_id)
        source_run = self._supervised.get(source_run_id)
        if (
            not current.supported
            or current.status != "READY"
            or current.source is None
            or current.source_fingerprint is None
            or current.requirements_review is None
            or current.qualification_review is None
            or current.selection_review is None
        ):
            raise EmployerReviewError("Complete the current saved-source readiness chain first")
        capture = getattr(current.source, "capture", None)
        if capture is not None:
            if (
                source_run.id != capture.run_id
                or source_run.browser_session_id != capture.browser_session_id
                or source_run.workflow_id != capture.workflow_id
                or source_run.page_fingerprint != capture.page_fingerprint
            ):
                raise EmployerReviewError("Source run is not the exact saved job capture")
        elif source_run.workflow_id != current.workflow_id:
            raise EmployerReviewError("Uncaptured source cannot authorize another workflow")
        version = self._knowledge.get_version_record(current.selection_review.document_version_id)
        document = self._knowledge.get_document(version.document_id) if version else None
        if (
            version is None
            or document is None
            or document.archived
            or document.profile_id != current.profile_id
        ):
            raise EmployerReviewError("The reviewed immutable application document is unavailable")
        return EmployerSourceContext(
            application_id=application_id,
            job_id=current.job_id,
            profile_id=current.profile_id,
            workflow_id=current.workflow_id,
            source_workflow_id=source_run.workflow_id,
            source_run_id=source_run.id,
            source_session_id=source_run.browser_session_id,
            source_fingerprint=current.source_fingerprint,
            readiness_fingerprint=self._fingerprint(
                {
                    "requirements": current.requirements_review.model_dump(mode="json"),
                    "qualification": current.qualification_review.model_dump(mode="json"),
                    "selection": current.selection_review.model_dump(mode="json"),
                }
            ),
            claims_fingerprint=self._fingerprint(
                {
                    "claims": [
                        c.model_dump(mode="json")
                        for c in sorted(current.evidence_claims, key=lambda claim: claim.id)
                    ]
                }
            ),
            document_version_id=version.id,
            document_sha256=version.sha256,
        )

    def preview(
        self, application_id: str, request: EmployerHandoffPreviewRequest
    ) -> EmployerHandoffAdmission:
        context = self.source_context(application_id, request.run_id)
        source_run = self._supervised.get(request.run_id)
        session = self._browser.get_session(context.source_session_id)
        if session.state is not BrowserSessionState.USER_TAKEOVER:
            raise EmployerReviewError("Capture the source job in a user-review session first")
        source = self._readiness.snapshot(application_id).source
        if source is None or getattr(source, "capture", None) is None:
            raise EmployerReviewError("Employer handoff requires an exact saved board capture")
        fresh_source = self._supervised.review_employer_source(source_run.id)
        expected_source = {
            key: getattr(source, key, None)
            for key in ("external_id", "title", "employer", "location", "description", "source_url")
        }
        if fresh_source != expected_source:
            raise EmployerReviewError(
                "Saved job content changed; import and review the current source"
            )
        observation = self._browser.get_session(session.id).observation
        if (
            observation is None
            or observation.private_context is not None
            or observation.page_fingerprint != request.expected_page_fingerprint
            or source_run.page_fingerprint != observation.page_fingerprint
            or observation.modals
        ):
            raise EmployerReviewError("The current page is not the exact saved source job")
        controls = [c for c in observation.controls if c.control_key == request.control_key]
        if (
            len(controls) != 1
            or controls[0].observed_target is None
            or not is_exact_unique_control(controls[0], observation.controls)
            or controls[0].observed_target.source_sequence != observation.sequence
            or not re.fullmatch(
                r"(?:apply(?: now)?|apply on (?:company|employer)(?: website)?|"
                r"apply for (?:this )?(?:job|position))",
                controls[0].label or controls[0].text,
                re.I,
            )
        ):
            raise EmployerReviewError(
                "An exact current observed employer application link is required"
            )
        now = utc_now()
        admission_id = str(uuid4())
        target = controls[0].observed_target
        payload: dict[str, object] = dict(
            id=admission_id,
            context=context.model_dump(mode="json"),
            target=target.model_dump(mode="json"),
            control_key=request.control_key,
            source_page_fingerprint=observation.page_fingerprint,
            target_profile_name="employer_" + uuid4().hex,
        )
        value = EmployerHandoffAdmission.model_validate(
            payload
            | dict(
                review_fingerprint=self._fingerprint(payload),
                state="PREPARED",
                created_at=now,
                updated_at=now,
                expires_at=now + timedelta(minutes=5),
            )
        )
        self._repository.add_admission(value)
        return value

    def launch(
        self, application_id: str, admission_id: str, approval: EmployerHandoffApproval
    ) -> SupervisedPortalRunSnapshot:
        admission = self._repository.admission(admission_id)
        if (
            admission.context.application_id != application_id
            or self.source_context(application_id, admission.context.source_run_id)
            != admission.context
        ):
            raise EmployerReviewError("Source, candidate or document evidence changed after review")
        session = self._browser.create_employer_target(admission_id, approval)
        return self._supervised.adopt_employer_target(
            session, admission_fingerprint=admission.review_fingerprint
        )

    def _destination(
        self, admission: EmployerHandoffAdmission, run_id: str, expected_page: str | None = None
    ) -> tuple[SupervisedPortalRunSnapshot, BrowserObservation]:
        run = self._supervised.get(run_id)
        if (
            admission.state != "LAUNCHED"
            or run.state
            not in {
                SupervisedPortalRunState.AWAITING_USER,
                SupervisedPortalRunState.READY_TO_SUBMIT,
            }
            or run.browser_session_id != admission.target_session_id
            or run.workflow_id != admission.context.workflow_id
            or not self._repository.is_private_session(run.browser_session_id)
            or self.source_context(
                admission.context.application_id, admission.context.source_run_id
            )
            != admission.context
        ):
            raise EmployerReviewError("Destination or source authority is unavailable or stale")
        session = self._browser.get_session(run.browser_session_id)
        if session.state is not BrowserSessionState.USER_TAKEOVER:
            raise EmployerReviewError("Capture the destination in a user-review session first")
        observation = self._browser.observe(session.id).observation
        if (
            observation is None
            or observation.private_context is None
            or observation.origin != admission.target.origin
            or session.allowed_origins != [admission.target.origin]
            or session.profile_name != admission.target_profile_name
            or observation.private_context.target_fingerprint != admission.target.fingerprint
            or observation.modals
            or observation.page_type in {"LOGIN", "MFA", "CAPTCHA", "ASSESSMENT"}
            or (expected_page is not None and observation.page_fingerprint != expected_page)
        ):
            raise EmployerReviewError(
                "The exact reviewed destination context changed or needs attention"
            )
        return run, observation

    def _identity(
        self, observation: BrowserObservation, request: EmployerIdentityReviewRequest
    ) -> EmployerJobIdentity:
        proof: dict[str, object] = request.model_dump(
            mode="json", exclude={"run_id", "expected_page_fingerprint"}
        )
        if request.evidence_kind == "STRUCTURED_POSTING":
            matches = [
                p
                for p in observation.structured_job_postings
                if p.employer == request.employer
                and p.title == request.title
                and p.identifier == request.job_identifier
            ]
            if not observation.structured_job_postings_complete or len(matches) != 1:
                raise EmployerReviewError(
                    "The exact structured destination job identity is not observed"
                )
            proof["posting"] = matches[0].model_dump(mode="json")
        else:
            # This is a candidate for explicit native review, never inferred equivalence.
            proof["headings"] = [h.model_dump(mode="json") for h in observation.headings]
            proof["page_fingerprint"] = observation.page_fingerprint
        return EmployerJobIdentity(
            evidence_kind=request.evidence_kind,
            employer=request.employer,
            title=request.title,
            job_identifier=request.job_identifier,
            evidence_fingerprint=self._fingerprint(proof),
        )

    def _binding_payload(
        self,
        admission: EmployerHandoffAdmission,
        request: EmployerIdentityReviewRequest,
        binding_id: str,
    ) -> dict[str, object]:
        run, observation = self._destination(
            admission, request.run_id, request.expected_page_fingerprint
        )
        private = observation.private_context
        assert private is not None
        return dict(
            id=binding_id,
            admission_id=admission.id,
            context=admission.context.model_dump(mode="json"),
            run_id=run.id,
            browser_session_id=run.browser_session_id,
            destination_origin=observation.origin,
            destination_target_fingerprint=private.target_fingerprint,
            destination_url_fingerprint=private.current_url_fingerprint,
            identity=self._identity(observation, request).model_dump(mode="json"),
            account_context_fingerprint=private.account_context_fingerprint,
            browser_context_id=private.browser_context_id,
            page_fingerprint=observation.page_fingerprint,
        )

    def preview_binding(
        self, application_id: str, admission_id: str, request: EmployerIdentityReviewRequest
    ) -> EmployerDestinationBinding:
        admission = self._repository.admission(admission_id)
        if admission.context.application_id != application_id:
            raise EmployerReviewError("Admission belongs to another application")
        prior = self._repository.binding_for_session(admission.target_session_id or "")
        if prior is not None and prior.status == "ACTIVE":
            raise EmployerReviewError(
                "Revoke the prior destination binding before replacing its identity"
            )
        binding_id = prior.id if prior else str(uuid4())
        payload = self._binding_payload(admission, request, binding_id)
        now = utc_now()
        session = self._browser.get_session(admission.target_session_id or "")
        assert session.observation is not None
        value = EmployerDestinationBinding.model_validate(
            payload
            | dict(
                revision=prior.revision + 1 if prior else 1,
                status="PREPARED",
                observation_sequence=session.observation.sequence,
                review_fingerprint=self._fingerprint(payload),
                created_at=prior.created_at if prior else now,
                updated_at=now,
            )
        )
        self._repository.save_binding(value, expected_revision=prior.revision if prior else None)
        return value

    def approve_binding(
        self, application_id: str, binding_id: str, approval: EmployerBindingApproval
    ) -> EmployerDestinationBinding:
        value = self._repository.binding(binding_id)
        if (
            value.context.application_id != application_id
            or value.status != "PREPARED"
            or value.revision != approval.expected_revision
            or value.review_fingerprint != approval.expected_review_fingerprint
        ):
            raise EmployerReviewError("Destination binding review is stale")
        admission = self._repository.admission(value.admission_id)
        request = EmployerIdentityReviewRequest(
            run_id=value.run_id,
            expected_page_fingerprint=value.page_fingerprint,
            evidence_kind=value.identity.evidence_kind,
            employer=value.identity.employer,
            title=value.identity.title,
            job_identifier=value.identity.job_identifier,
        )
        if (
            self._fingerprint(self._binding_payload(admission, request, value.id))
            != value.review_fingerprint
        ):
            raise EmployerReviewError(
                "Destination job, account or source evidence changed after review"
            )
        active = value.model_copy(
            update={"revision": value.revision + 1, "status": "ACTIVE", "updated_at": utc_now()}
        )
        self._repository.save_binding(active, expected_revision=value.revision)
        return active

    def revoke_binding(
        self, application_id: str, binding_id: str, approval: EmployerBindingRevocation
    ) -> EmployerDestinationBinding:
        value = self._repository.binding(binding_id)
        if (
            value.context.application_id != application_id
            or value.revision != approval.expected_revision
        ):
            raise EmployerReviewError("Destination binding changed before revocation")
        revoked = value.model_copy(
            update={"revision": value.revision + 1, "status": "REVOKED", "updated_at": utc_now()}
        )
        self._repository.save_binding(revoked, expected_revision=value.revision)
        return revoked

    def require_current_binding(
        self, binding_id: str, expected_revision: int
    ) -> EmployerDestinationBinding:
        value = self._repository.binding(binding_id)
        if value.status != "ACTIVE" or value.revision != expected_revision:
            raise EmployerReviewError("An active exact destination binding revision is required")
        admission = self._repository.admission(value.admission_id)
        _, observation = self._destination(admission, value.run_id)
        private = observation.private_context
        assert private is not None
        if (
            private.browser_context_id != value.browser_context_id
            or private.account_context_fingerprint != value.account_context_fingerprint
            or private.current_url_fingerprint != value.destination_url_fingerprint
        ):
            raise EmployerReviewError(
                "Destination URL, account or browser context changed; review it again"
            )
        return value

    def validate_operation_binding(
        self,
        binding_id: str,
        expected_revision: int,
        session: BrowserSessionSnapshot,
    ) -> EmployerDestinationBinding:
        """Internal read-only gate for a freshly observed runtime session, including ACTIVE."""
        value = self._repository.binding(binding_id)
        admission = self._repository.admission(value.admission_id)
        run = self._supervised.get(value.run_id)
        observed = session.observation
        private = observed.private_context if observed else None
        if (
            value.status != "ACTIVE"
            or value.revision != expected_revision
            or admission.state != "LAUNCHED"
            or admission.target_session_id != session.id
            or value.context != admission.context
            or value.browser_session_id != session.id
            or session.workflow_id != value.context.workflow_id
            or session.profile_name != admission.target_profile_name
            or session.state not in {BrowserSessionState.ACTIVE, BrowserSessionState.USER_TAKEOVER}
            or run.browser_session_id != session.id
            or run.workflow_id != session.workflow_id
            or run.state
            not in {
                SupervisedPortalRunState.AWAITING_USER,
                SupervisedPortalRunState.READY_TO_SUBMIT,
            }
            or not self._repository.is_private_session(session.id)
            or self.source_context(value.context.application_id, value.context.source_run_id)
            != value.context
            or observed is None
            or private is None
            or observed.origin != value.destination_origin
            or session.allowed_origins != [value.destination_origin]
            or observed.modals
            or observed.page_type in {"LOGIN", "MFA", "CAPTCHA", "ASSESSMENT", "CONFIRMATION"}
            or private.target_fingerprint != value.destination_target_fingerprint
            or private.browser_context_id != value.browser_context_id
            or private.account_context_fingerprint != value.account_context_fingerprint
            or private.current_url_fingerprint != value.destination_url_fingerprint
        ):
            raise EmployerReviewError("Current destination, source or document authority changed")
        return value

    def continue_after_native_navigation(
        self,
        before: EmployerDestinationBinding,
        result: BrowserActionResult,
        *,
        expected_authority: RuntimeOperationScope | None = None,
    ) -> EmployerDestinationBinding:
        """Derive one URL/page continuation only from a newly persisted exact Next effect.

        This is internal, never an approval request endpoint. A failure leaves the
        old binding pinned and requires review; it never blesses arbitrary browsing.
        """
        receipt = self._browser.consume_confirmed_operation(result)
        if expected_authority is not None and receipt.authority != expected_authority:
            raise EmployerReviewError("The confirmed Next belongs to another exact operation")
        if (
            receipt.authority.employer_binding_id != before.id
            or receipt.authority.employer_binding_revision != before.revision
            or receipt.authority.application_id != before.context.application_id
            or receipt.authority.run_id != before.run_id
            or receipt.session_id != before.browser_session_id
            or receipt.current_url_fingerprint != before.destination_url_fingerprint
            or receipt.account_context_fingerprint != before.account_context_fingerprint
            or receipt.browser_context_id != before.browser_context_id
            or receipt.action_fingerprint != action_fingerprint(result.action)
        ):
            raise EmployerReviewError("The confirmed operation belongs to another binding")
        current = self._repository.binding(before.id)
        admission = self._repository.admission(before.admission_id)
        if (
            admission.state != "LAUNCHED"
            or admission.target_session_id != before.browser_session_id
            or admission.context != before.context
            or not self._repository.is_private_session(before.browser_session_id)
        ):
            raise EmployerReviewError("Destination admission changed before continuation")
        observed = result.observation
        private = observed.private_context
        if (
            current != before
            or before.status != "ACTIVE"
            or not result.verified
            or result.error is not None
            or result.session_id != before.browser_session_id
            or result.action.kind is not BrowserActionKind.CLICK
            or result.action.verification.kind is not VerificationKind.APPLICATION_STAGE_ADVANCED
            or result.action.verification.value is None
            or private is None
            or private.current_url_fingerprint is None
            or private.browser_context_id != before.browser_context_id
            or private.account_context_fingerprint != before.account_context_fingerprint
            or private.target_fingerprint != before.destination_target_fingerprint
            or observed.origin != before.destination_origin
            or self.source_context(before.context.application_id, before.context.source_run_id)
            != before.context
        ):
            raise EmployerReviewError(
                "Verified destination continuation is unavailable; review the binding"
            )
        proof = NativeNavigationProof.model_validate_json(result.action.verification.value)
        if receipt.page_fingerprint != proof.source_page_fingerprint or not verify_navigation(
            proof, observed
        ):
            raise EmployerReviewError(
                "The executed native Next did not prove an application continuation"
            )
        persisted = [
            item for item in self._browser.list_actions(result.session_id) if item.id == result.id
        ]
        if persisted != [result]:
            raise EmployerReviewError("The exact native action evidence is unavailable")
        fresh_session = self._browser.observe(result.session_id)
        fresh = fresh_session.observation
        if (
            fresh is None
            or fresh.private_context != private
            or fresh.page_fingerprint != observed.page_fingerprint
            or fresh_session.allowed_origins != [before.destination_origin]
        ):
            raise EmployerReviewError("The destination changed after the verified Next")
        if fresh.structured_job_postings != observed.structured_job_postings:
            raise EmployerReviewError(
                "Destination identity evidence changed after the exact effect"
            )
        if fresh.structured_job_postings:
            matching = [
                p
                for p in fresh.structured_job_postings
                if p.employer == before.identity.employer
                and p.title == before.identity.title
                and p.identifier == before.identity.job_identifier
            ]
            if not fresh.structured_job_postings_complete or len(matching) != 1:
                raise EmployerReviewError("Destination job identity changed during continuation")
        continuation = EmployerBindingContinuation(
            prior_revision=before.revision,
            browser_action_id=result.id,
            action_fingerprint=action_fingerprint(result.action),
            from_url_fingerprint=before.destination_url_fingerprint,
            from_page_fingerprint=proof.source_page_fingerprint,
        )
        updated = before.model_copy(
            update={
                "revision": before.revision + 1,
                "destination_url_fingerprint": private.current_url_fingerprint,
                "page_fingerprint": fresh.page_fingerprint,
                "observation_sequence": fresh.sequence,
                "continuation": continuation,
                "updated_at": utc_now(),
            }
        )
        self._repository.save_binding(updated, expected_revision=before.revision)
        return updated
