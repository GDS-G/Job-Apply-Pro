"""Separately reviewed final submit, with durable admission before any browser I/O."""

import re
from datetime import timedelta

from sqlalchemy import select

from job_apply_pro.browser.native_final_submission import (
    build_final_action,
    final_proof,
    observed_identities,
    submission_evidence,
    validate_final_action,
)
from job_apply_pro.browser.operation_permits import RuntimeOperationScope, action_fingerprint
from job_apply_pro.domain.application_authorization import authority_fingerprint
from job_apply_pro.domain.browser import BrowserAction, BrowserSessionSnapshot, BrowserSessionState
from job_apply_pro.domain.final_submission import (
    FinalJobIdentity,
    FinalReviewedAnswer,
    FinalSubmissionApproval,
    FinalSubmissionEvent,
    FinalSubmissionPreview,
    FinalSubmissionReceipt,
    FinalSubmissionRequest,
    FinalSubmissionResult,
)
from job_apply_pro.domain.job_discovery import GreenhouseJobReview
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.application_authority import ApplicationAuthorityService
from job_apply_pro.services.full_application import FullApplicationService
from job_apply_pro.storage.application_authorization_context import answer_pin
from job_apply_pro.storage.final_submission_repository import FinalSubmissionRepository
from job_apply_pro.storage.models import ApplicationAnswerRow, DocumentVersionRow

_SECRET = re.compile(
    r"\b(?:password|passphrase|social security|ssn|taxpayer|security code|card number|"
    r"bank account|routing number|recovery code|api key|private key)\b",
    re.I,
)


def _normal(value: str) -> str:
    return " ".join(value.casefold().split())


def _request(approval: FinalSubmissionApproval) -> FinalSubmissionRequest:
    return FinalSubmissionRequest.model_validate(
        approval.model_dump(exclude={"expected_review_fingerprint", "confirmation_phrase"})
    )


class _FinalAuthority:
    def __init__(self, service: "FinalSubmissionService", receipt: FinalSubmissionReceipt) -> None:
        self.service, self.receipt = service, receipt

    def validate_runtime_operation(
        self, session: BrowserSessionSnapshot, action: BrowserAction
    ) -> RuntimeOperationScope:
        stored = self.service.repository.get(self.receipt.id)
        if stored != self.receipt or stored.status != "DISPATCHING":
            raise ValueError("Final approval is no longer pending this exact operation")
        preview = self.service._preview(
            stored.preview.context.application_id,
            stored.preview.request,
            observed=session,
            allowed_receipt_id=stored.id,
        )
        expected = build_final_action(stored.preview, stored.id)
        if preview != stored.preview or action_fingerprint(action) != action_fingerprint(expected):
            raise ValueError("The exact final review changed before dispatch")
        c = preview.context
        return RuntimeOperationScope(
            operation_id=stored.id,
            purpose="FINAL_SUBMISSION",
            application_id=c.application_id,
            run_id=c.run_id,
            control_key=preview.control_key,
            source_authority_fingerprint=preview.review_fingerprint,
            employer_binding_id=c.destination_binding_id,
            employer_binding_revision=c.destination_binding_revision,
        )


class FinalSubmissionService:
    def __init__(
        self,
        authority: ApplicationAuthorityService,
        repository: FinalSubmissionRepository,
        *,
        enabled: bool,
    ) -> None:
        self.authority, self.repository, self.enabled = authority, repository, enabled

    def _preview(
        self,
        application_id: str,
        request: FinalSubmissionRequest,
        *,
        observed: BrowserSessionSnapshot | None = None,
        allowed_receipt_id: str | None = None,
    ) -> FinalSubmissionPreview:
        run = self.authority.supervised.get(request.run_id)
        session = observed or self.authority.browser.observe(run.browser_session_id)
        context = self.authority.preview(
            application_id, request, observed=session, allowed_final_receipt_id=allowed_receipt_id
        )
        observation = session.observation
        assert observation is not None
        plan = FullApplicationService().assess_observation(PortalKind(context.portal), observation)
        controls = [
            c for c in observation.controls if c.control_key == plan.final_submission_control_key
        ]
        if len(controls) != 1 or controls[0].locator is None:
            raise ValueError("Final review requires one exact observed native submit control")
        control = controls[0]
        assert control.locator is not None
        ready = self.authority.readiness.snapshot(application_id)
        source = ready.source
        if source is None:
            raise ValueError("Reviewed job source is unavailable")
        if context.destination_binding_id is not None:
            assert context.destination_binding_revision is not None
            binding = self.authority.employer.validate_operation_binding(
                context.destination_binding_id, context.destination_binding_revision, session
            )
            identity = FinalJobIdentity(
                employer=binding.identity.employer,
                title=binding.identity.title,
                external_id=binding.identity.job_identifier,
            )
        else:
            identity = FinalJobIdentity(
                employer=source.employer,
                title=source.title,
                external_id=source.posting_id
                if isinstance(source, GreenhouseJobReview)
                else source.external_id,
            )
        if observed_identities(observation) != {identity.fingerprint}:
            raise ValueError("Final review must show the exact reviewed employer, title and job ID")
        answers = []
        with self.authority.sessions() as db:
            rows = list(
                db.scalars(
                    select(ApplicationAnswerRow)
                    .where(ApplicationAnswerRow.application_id == application_id)
                    .order_by(ApplicationAnswerRow.id)
                )
            )
            if {r.id for r in rows} != set(request.answer_ids):
                raise ValueError("Final review must include every saved application answer")
            pins = {p.answer_id: p for p in context.answers}
            for row in rows:
                if answer_pin(row, self.authority.cipher) != pins[row.id]:
                    raise ValueError("Reviewed answer changed during final review")
                question = (
                    self.authority.cipher.decrypt_bytes(
                        row.encrypted_question, context=f"application-answer:{row.id}:question"
                    ).decode()
                    if row.encrypted_question
                    else row.canonical_field
                )
                value = self.authority.cipher.decrypt_bytes(
                    row.encrypted_value, context=f"application-answer:{row.id}:value"
                ).decode()
                if (
                    not value.strip()
                    or _SECRET.search(question)
                    or _SECRET.search(row.canonical_field.replace("_", " "))
                    or _normal(question + " " + value) not in _normal(observation.visible_text)
                ):
                    raise ValueError(
                        "Every final answer must be visibly paired with its reviewed question"
                    )
                answers.append(
                    FinalReviewedAnswer(
                        answer_id=row.id,
                        revision=row.revision,
                        question=question,
                        value=value,
                    )
                )
            version = db.get(DocumentVersionRow, context.document_version_id)
            if (
                version is None
                or version.sha256 != context.document_sha256
                or _normal(version.file_name) not in _normal(observation.visible_text)
            ):
                raise ValueError("The selected immutable document must appear in final review")
            document_name = version.file_name
        payload: dict[str, object] = dict(
            context=context.model_dump(mode="json"),
            request=request.model_dump(mode="json"),
            identity=identity.model_dump(mode="json"),
            page_fingerprint=observation.page_fingerprint,
            plan_fingerprint=plan.review_fingerprint,
            control_key=control.control_key,
            control_label=(control.label or control.text or control.field_name).strip(),
            locator=control.locator.model_dump(mode="json"),
            document_name=document_name,
            summary_text=observation.visible_text,
            answers=[a.model_dump(mode="json") for a in answers],
            checks=[],
            summary_fingerprint=authority_fingerprint({"text": observation.visible_text}),
        )
        preview = FinalSubmissionPreview.model_validate(
            payload | {"review_fingerprint": authority_fingerprint(payload)}
        )
        # Reuse the exact worker-side guard; a syntactically final button is not readiness.
        validate_final_action(
            build_final_action(preview, "00000000-0000-4000-8000-000000000001"),
            observation,
            preview.control_key,
        )
        return preview

    def preview(
        self, application_id: str, request: FinalSubmissionRequest
    ) -> FinalSubmissionPreview:
        run = self.authority.supervised.get(request.run_id)
        observed = self.authority.browser.observe(run.browser_session_id)
        if observed.state is not BrowserSessionState.USER_TAKEOVER:
            raise ValueError("Review the exact final application in user takeover first")
        preview = self._preview(application_id, request, observed=observed)
        self.repository.require_available(preview)
        return preview

    @staticmethod
    def result(receipt: FinalSubmissionReceipt) -> FinalSubmissionResult:
        return FinalSubmissionResult(
            receipt_id=receipt.id,
            application_id=receipt.preview.context.application_id,
            status=receipt.status,
            browser_action_id=receipt.events[-1].browser_action_id,
            notice="Exact application receipt was verified; no repeat is permitted."
            if receipt.status == "CONFIRMED"
            else (
                "Submission is not proven. Approval is consumed; "
                "reconcile read-only, never resubmit."
            ),
        )

    def submit(
        self, application_id: str, approval: FinalSubmissionApproval
    ) -> FinalSubmissionResult:
        if not self.enabled:
            raise ValueError("Final submission is disabled by local policy")
        preview = self.preview(application_id, _request(approval))
        if preview.review_fingerprint != approval.expected_review_fingerprint:
            raise ValueError("Final review changed; inspect the current complete application again")
        receipt = self.repository.admit(preview, approval, utc_now())
        browser, session_id = self.authority.browser, preview.context.browser_session_id
        action = build_final_action(preview, receipt.id)
        result = None
        evidence = None
        try:
            browser.resume(session_id)
            permit = browser.prepare_operation(session_id, action, _FinalAuthority(self, receipt))
            result = browser.execute_permitted_action(session_id, action, permit)
            if (
                result.session_id == session_id
                and result.verified
                and result.error is None
                and action_fingerprint(result.action) == action_fingerprint(action)
            ):
                trusted = browser.consume_confirmed_operation(result)
                if (
                    trusted.authority.operation_id == receipt.id
                    and trusted.authority.purpose == "FINAL_SUBMISSION"
                    and trusted.authority.source_authority_fingerprint == preview.review_fingerprint
                ):
                    evidence = submission_evidence(
                        final_proof(preview, receipt.id), result.observation
                    )
        except Exception:
            # Once admission is committed, all failures remain terminal and never retry.
            # Exception details can contain private provider content, so do not expose them.
            evidence = None
        finally:
            try:
                current = browser.get_session(session_id)
                if current.state is BrowserSessionState.ACTIVE:
                    browser.takeover(session_id)
            except (LookupError, RuntimeError, ValueError):
                pass
        receipt = self.repository.append(
            receipt,
            FinalSubmissionEvent(
                status="CONFIRMED" if evidence else "UNCERTAIN",
                occurred_at=utc_now(),
                browser_action_id=result.id
                if result is not None and result.session_id == session_id
                else None,
                evidence_fingerprint=evidence,
                evidence_observation=result.observation if evidence and result else None,
                reason="OBSERVED_RECEIPT" if evidence else "UNPROVEN",
            ),
        )
        return self.result(receipt)

    def reconcile(self, application_id: str, receipt_id: str) -> FinalSubmissionResult:
        """Observe only. Never resume, click, refill, grant retry, or clear runtime uncertainty."""
        receipt = self.repository.get(receipt_id)
        if receipt.preview.context.application_id != application_id:
            raise ValueError("Final submission belongs to another application")
        if receipt.status == "CONFIRMED":
            return self.result(receipt)
        action_id = receipt.events[-1].browser_action_id
        if action_id is None:
            raise ValueError("No exact stored browser action exists for read-only reconciliation")
        c = receipt.preview.context
        browser = self.authority.browser
        candidates = [a for a in browser.list_actions(c.browser_session_id) if a.id == action_id]
        expected = build_final_action(receipt.preview, receipt.id)
        redacted = expected.model_copy(
            update={"verification": expected.verification.model_copy(update={"value": None})}
        )
        if (
            len(candidates) != 1
            or candidates[0].action != redacted
            or candidates[0].session_id != c.browser_session_id
            or candidates[0].created_at < receipt.events[0].occurred_at
        ):
            raise ValueError("Stored browser action does not match this final approval")
        observed = browser.observe(c.browser_session_id)
        after = observed.observation
        now = utc_now()
        if (
            observed.id != c.browser_session_id
            or observed.workflow_id != c.workflow_id
            or observed.profile_name != c.profile_name
            or observed.engine.value != c.engine
            or observed.allowed_origins != [c.origin]
            or after is None
            or after.observed_at > now + timedelta(seconds=5)
            or now - after.observed_at > timedelta(minutes=2)
            or after.observed_at < candidates[0].created_at
        ):
            raise ValueError("Fresh original-session receipt evidence is required")
        evidence = submission_evidence(final_proof(receipt.preview, receipt.id), after)
        if evidence is None:
            raise ValueError("Exact application receipt remains unproven; no retry is permitted")
        value = self.repository.append(
            receipt,
            FinalSubmissionEvent(
                status="CONFIRMED",
                occurred_at=now,
                browser_action_id=action_id,
                evidence_fingerprint=evidence,
                evidence_observation=after,
                reason="RECONCILED_RECEIPT",
            ),
        )
        return self.result(value)
