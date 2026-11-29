"""Internal one-use Next continuation. No endpoint accepts a derived context or proof."""

from job_apply_pro.browser.native_application_operations import (
    NativeNavigationProof,
    verify_navigation,
)
from job_apply_pro.browser.operation_permits import RuntimeOperationScope, action_fingerprint
from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorization,
    ApplicationNavigationContinuation,
    ApplicationStepReceipt,
    AuthorizedApplicationAction,
    authority_fingerprint,
)
from job_apply_pro.domain.browser import BrowserActionKind, BrowserActionResult, VerificationKind
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.application_authority import ApplicationAuthorityService
from job_apply_pro.services.application_coordinator import ApplicationEffectEvidence


def continue_native_navigation(
    service: ApplicationAuthorityService,
    grant: ApplicationAuthorization,
    receipt: ApplicationStepReceipt,
    result: BrowserActionResult,
    evidence: ApplicationEffectEvidence,
) -> ApplicationAuthorization:
    """Consume exactly one runtime proof, then append only URL/binding revision changes."""
    before = grant.effective_context
    if (
        service.repository.get(grant.id) != grant
        or service.repository.get_step(receipt.id) != receipt
        or grant.status != "ACTIVE"
        or receipt.authorization_id != grant.id
        or receipt.authorization_revision != grant.revision
        or receipt.context_fingerprint != before.fingerprint
        or receipt.state != "VERIFIED"
        or receipt.plan.action is not AuthorizedApplicationAction.NAVIGATE
        or result.session_id != before.browser_session_id
        or not result.verified
        or result.error is not None
        or result.attempts != 1
        or result.action.kind is not BrowserActionKind.CLICK
        or result.action.verification.kind is not VerificationKind.APPLICATION_STAGE_ADVANCED
        or result.action.verification.value is None
    ):
        raise ValueError("One exact verified native navigation is required")
    expected_evidence = ApplicationEffectEvidence(
        receipt_id=receipt.id,
        application_id=before.application_id,
        run_id=before.run_id,
        browser_session_id=before.browser_session_id,
        operation_key=receipt.plan.operation_key,
        page_fingerprint_before=receipt.plan.page_fingerprint,
        page_fingerprint_after=result.observation.page_fingerprint,
        execution_id=result.id,
        action_fingerprint=action_fingerprint(result.action),
        verified=True,
        error=None,
    )
    if evidence != expected_evidence or receipt.result_fingerprint != authority_fingerprint(
        evidence.model_dump(mode="json")
    ):
        raise ValueError("Navigation journal and native evidence differ")
    proof = NativeNavigationProof.model_validate_json(result.action.verification.value)
    observed = result.observation
    after = observed.authority_context
    if (
        proof.source_page_fingerprint != receipt.plan.page_fingerprint
        or proof.origin != before.origin
        or not verify_navigation(proof, observed)
        or after is None
        or after.current_url_fingerprint is None
        or after.browser_context_id != before.browser_context_id
        or after.account_context_fingerprint != before.account_context_fingerprint
        or observed.origin != before.origin
    ):
        raise ValueError("The exact Next did not preserve browser and account authority")
    expected_scope = RuntimeOperationScope(
        operation_id=receipt.id,
        application_id=before.application_id,
        run_id=before.run_id,
        control_key=receipt.plan.control_key,
        source_authority_fingerprint=before.fingerprint,
        employer_binding_id=before.destination_binding_id,
        employer_binding_revision=before.destination_binding_revision,
    )
    binding_revision = None
    if before.destination_binding_id is not None:
        bindings = [
            value
            for value in service.employer.state(before.application_id).bindings
            if value.id == before.destination_binding_id
        ]
        if len(bindings) != 1 or bindings[0].revision != before.destination_binding_revision:
            raise ValueError("The reviewed employer binding changed")
        updated_binding = service.employer.continue_after_native_navigation(
            bindings[0],
            result,
            expected_authority=expected_scope,
        )
        employer_link = updated_binding.continuation
        if (
            updated_binding.id != before.destination_binding_id
            or updated_binding.revision != bindings[0].revision + 1
            or updated_binding.destination_url_fingerprint != after.current_url_fingerprint
            or employer_link is None
            or employer_link.prior_revision != bindings[0].revision
            or employer_link.browser_action_id != result.id
            or employer_link.action_fingerprint != action_fingerprint(result.action)
            or employer_link.from_url_fingerprint != before.current_url_fingerprint
            or employer_link.from_page_fingerprint != receipt.plan.page_fingerprint
        ):
            raise ValueError("Employer continuation lacks this exact native action linkage")
        binding_revision = updated_binding.revision
    else:
        runtime = service.browser.consume_confirmed_operation(result)
        if (
            runtime.authority != expected_scope
            or (
                runtime.session_id,
                runtime.workflow_id,
                runtime.engine,
                runtime.profile_name,
                runtime.allowed_origins,
                runtime.browser_context_id,
                runtime.account_context_fingerprint,
                runtime.current_url_fingerprint,
                runtime.page_fingerprint,
                runtime.action_fingerprint,
            )
            != (
                before.browser_session_id,
                before.workflow_id,
                before.engine,
                before.profile_name,
                (before.origin,),
                before.browser_context_id,
                before.account_context_fingerprint,
                before.current_url_fingerprint,
                receipt.plan.page_fingerprint,
                action_fingerprint(result.action),
            )
            or observed.private_context is not None
        ):
            raise ValueError("The confirmed native operation belongs to another scope")
    if [
        value for value in service.browser.list_actions(result.session_id) if value.id == result.id
    ] != [result]:
        raise ValueError("The exact persisted native action is unavailable")
    link = ApplicationNavigationContinuation(
        prior_revision=grant.revision,
        receipt_id=receipt.id,
        browser_action_id=result.id,
        action_fingerprint=action_fingerprint(result.action),
        from_context_fingerprint=before.fingerprint,
        from_page_fingerprint=receipt.plan.page_fingerprint,
        to_page_fingerprint=observed.page_fingerprint,
        current_url_fingerprint=after.current_url_fingerprint,
        destination_binding_revision=binding_revision,
    )
    derived = ApplicationAuthorization.model_validate(
        grant.model_dump()
        | {
            "revision": grant.revision + 1,
            "updated_at": utc_now(),
            "continuations": (*grant.continuations, link),
        }
    )
    fresh = service.browser.observe(before.browser_session_id)
    if (
        fresh.observation is None
        or fresh.observation.page_fingerprint != observed.page_fingerprint
        or fresh.observation.authority_context != after
        or fresh.observation.private_context != observed.private_context
        or fresh.observation.structured_job_postings != observed.structured_job_postings
        or service.refresh(derived, observed=fresh) != derived.effective_context
    ):
        raise ValueError("Application, source, account or immutable data changed after Next")
    return service.repository.continue_navigation(grant.id, grant.revision, link, utc_now())
