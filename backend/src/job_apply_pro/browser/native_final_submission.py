"""Strict native final-submit postcondition; bare thank-you text is never proof."""

import re

from pydantic import BaseModel, ConfigDict, Field

from job_apply_pro.domain.application_authorization import authority_fingerprint
from job_apply_pro.domain.application_routing import FullApplicationAction
from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserActionKind,
    BrowserObservation,
    BrowserPermission,
    BrowserVerification,
    ConfirmationState,
    VerificationKind,
)
from job_apply_pro.domain.final_submission import FinalJobIdentity, FinalSubmissionPreview
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.services.application_observation import (
    has_attestation_control,
    is_exact_unique_control,
)
from job_apply_pro.services.full_application import FullApplicationService


class NativeFinalProof(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    operation_id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    summary: str = Field(pattern=r"^[a-f0-9]{64}$")
    identity: str = Field(pattern=r"^[a-f0-9]{64}$")
    portal: str
    origin: str
    page: str
    account: str = Field(pattern=r"^[a-f0-9]{64}$")
    browser: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


_RECEIPT = re.compile(
    r"(?im)^\s*application (?:confirmation|reference|receipt)(?: (?:id|number))?"
    r"\s*[:#]\s*([A-Za-z0-9][A-Za-z0-9_-]{5,99})\s*$"
)
_SUBMITTED = re.compile(
    r"(?i)\b(?:your application has been (?:successfully )?(?:submitted|received)|"
    r"application submitted successfully)\b"
)
_LEGAL = re.compile(
    r"(?i)\b(?:i (?:certify|agree|attest|consent)|"
    r"by (?:submitting|clicking).{0,100}(?:agree|consent|certify)|signature required)\b"
)


def validate_final_action(
    action: BrowserAction, observation: BrowserObservation, control_key: str
) -> None:
    proof = NativeFinalProof.model_validate_json(action.verification.value or "")
    plan = FullApplicationService().assess_observation(PortalKind(proof.portal), observation)
    controls = [c for c in observation.controls if c.control_key == control_key]
    if (
        len(controls) != 1
        or not is_exact_unique_control(controls[0], observation.controls)
        or controls[0].locator != action.locator
        or action.permission is not BrowserPermission.ELEVATED
        or not action.sensitive_value
        or action.coordinates is not None
        or action.url is not None
        or any(
            c.required and c.action is not FullApplicationAction.OBSERVE_ONLY for c in plan.controls
        )
        or not plan.supported
        or plan.page_type != "SUBMISSION_REVIEW"
        or plan.final_submission_control_key != control_key
        or any(
            c.required
            and (
                not c.visible
                or not c.native_required
                or not c.will_validate
                or not c.constraint_satisfied
                or c.accessible_invalid
            )
            for c in observation.controls
        )
        or observation.validation_errors
        or observation.modals
        or has_attestation_control(observation)
        or _LEGAL.search(observation.visible_text)
        or action.kind is not BrowserActionKind.CLICK
        or action.verification.kind is not VerificationKind.APPLICATION_SUBMITTED
        or not action.verification.value
        or action.value is not None
        or action.file_path is not None
        or action.confirmation is not ConfirmationState.CONFIRMED
    ):
        raise ValueError("Only the exact reviewed final native submission is supported")
    context = observation.authority_context
    if (
        context is None
        or observed_identities(observation) != {proof.identity}
        or proof.origin != observation.origin
        or proof.page != observation.page_fingerprint
        or proof.summary != authority_fingerprint({"text": observation.visible_text})
        or proof.account != context.account_context_fingerprint
        or proof.browser != context.browser_context_id
    ):
        raise ValueError("Final submission account, browser or page changed")


def final_proof(preview: FinalSubmissionPreview, operation_id: str) -> NativeFinalProof:
    c = preview.context
    return NativeFinalProof(
        operation_id=operation_id,
        summary=preview.summary_fingerprint,
        identity=preview.identity.fingerprint,
        portal=c.portal,
        origin=c.origin,
        page=preview.page_fingerprint,
        account=c.account_context_fingerprint,
        browser=c.browser_context_id,
    )


def build_final_action(preview: FinalSubmissionPreview, operation_id: str) -> BrowserAction:
    return BrowserAction(
        kind=BrowserActionKind.CLICK,
        locator=preview.locator,
        intended_result="Submit one separately reviewed exact application",
        verification=BrowserVerification(
            kind=VerificationKind.APPLICATION_SUBMITTED,
            value=final_proof(preview, operation_id).model_dump_json(),
        ),
        preconditions=[
            *preview.checks,
            BrowserVerification(kind=VerificationKind.LOCATOR_VISIBLE, locator=preview.locator),
        ],
        permission=BrowserPermission.ELEVATED,
        confirmation=ConfirmationState.CONFIRMED,
        sensitive_value=True,
    )


def submission_evidence(proof: NativeFinalProof, after: BrowserObservation) -> str | None:
    context = after.authority_context
    if (
        context is None
        or after.origin != proof.origin
        or after.page_fingerprint == proof.page
        or context.account_context_fingerprint != proof.account
        or context.browser_context_id != proof.browser
        or context.current_url_fingerprint is None
        or after.modals
        or after.validation_errors
        or after.page_type in {"LOGIN", "MFA", "CAPTCHA", "ASSESSMENT"}
        or has_attestation_control(after)
        or not _SUBMITTED.search(after.visible_text)
    ):
        return None
    receipts = _RECEIPT.findall(after.visible_text)
    if len(receipts) != 1:
        return None
    identities = observed_identities(after)
    if identities != {proof.identity}:
        return None
    return authority_fingerprint(
        {
            "operation_id": proof.operation_id,
            "portal": proof.portal,
            "identity": proof.identity,
            "account": proof.account,
            "browser": proof.browser,
            "origin": after.origin,
            "page": after.page_fingerprint,
            "url": context.current_url_fingerprint,
            "receipt": receipts[0],
        }
    )


def observed_identities(observation: BrowserObservation) -> set[str]:
    return {
        FinalJobIdentity(employer=p.employer, title=p.title, external_id=p.identifier).fingerprint
        for p in observation.structured_job_postings
        if p.identifier
    }
