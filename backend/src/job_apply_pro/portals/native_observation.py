"""Bounded real-page recognition without execution or confirmation authority."""

from job_apply_pro.domain.board_adapters import BoardDisposition, BoardStage
from job_apply_pro.domain.browser import BrowserObservation
from job_apply_pro.domain.portals import PortalCapability, PortalKind, PortalPageMatch
from job_apply_pro.portals.application_routing import (
    ApplicationRoutingError,
    application_url,
    portal_for_url,
)
from job_apply_pro.portals.board_adapters import BoardAdapter, BoardAdapterError
from job_apply_pro.services.application_observation import (
    has_attestation_control,
    infer_application_page_type,
)

_STAGE_CAPABILITIES = {
    BoardStage.SEARCH: ("JOB_SEARCH_RESULTS", PortalCapability.SEARCH),
    BoardStage.JOB_DETAIL: ("JOB_DETAIL", PortalCapability.JOB_EXTRACTION),
    BoardStage.APPLICATION: ("APPLICATION_FORM", PortalCapability.MULTI_PAGE_FORM),
    BoardStage.DOCUMENTS: ("DOCUMENT_UPLOAD", PortalCapability.DOCUMENT_UPLOAD),
    BoardStage.QUESTIONS: ("QUESTIONNAIRE", PortalCapability.QUESTIONNAIRE),
    BoardStage.REVIEW: ("SUBMISSION_REVIEW", PortalCapability.SUBMISSION),
}
_CHALLENGES = {
    "LOGIN": PortalCapability.LOGIN,
    "MFA": PortalCapability.MFA,
    "CAPTCHA": PortalCapability.CAPTCHA,
    "ASSESSMENT": PortalCapability.ASSESSMENT,
}


def native_observation_match(
    portal: PortalKind, observation: BrowserObservation
) -> PortalPageMatch | None:
    """Recognize unknown real board pages, never infer a confirmed submission."""
    if observation.page_type != "UNKNOWN":
        return None
    if portal in {
        PortalKind.GREENHOUSE,
        PortalKind.WORKDAY,
        PortalKind.TALEO,
        PortalKind.COMPANY_CAREERS,
    }:
        return _native_employer_match(portal, observation)
    try:
        assessment = BoardAdapter(portal).assess(observation)
    except BoardAdapterError:
        return None
    entry = _STAGE_CAPABILITIES.get(assessment.stage)
    if assessment.stage is BoardStage.INTERVENTION:
        challenge = next((reason for reason in assessment.reasons if reason in _CHALLENGES), None)
        if challenge is not None:
            entry = (challenge, _CHALLENGES[challenge])
    if entry is None:
        return None
    page_type, capability = entry
    return PortalPageMatch(
        portal=portal,
        capability=capability,
        page_type=page_type,
        confidence=1,
        matched_signals=["bounded-board-observation/1", assessment.assessment_fingerprint],
        page_fingerprint=observation.page_fingerprint,
        requires_user_intervention=(
            assessment.disposition
            in {
                BoardDisposition.USER_INTERVENTION,
                BoardDisposition.FINAL_SUBMISSION_GATE,
            }
            or capability in _CHALLENGES.values()
        ),
    )


def _native_employer_match(
    portal: PortalKind, observation: BrowserObservation
) -> PortalPageMatch | None:
    try:
        _, origin = application_url(observation.url)
        if origin != observation.origin or portal_for_url(observation.url) is not portal:
            return None
    except ApplicationRoutingError:
        return None
    page_type = infer_application_page_type(observation)
    capability = {
        "APPLICATION_FORM": PortalCapability.MULTI_PAGE_FORM,
        "DOCUMENT_UPLOAD": PortalCapability.DOCUMENT_UPLOAD,
        "QUESTIONNAIRE": PortalCapability.QUESTIONNAIRE,
        "SUBMISSION_REVIEW": PortalCapability.SUBMISSION,
    }.get(page_type)
    if capability is None:
        return None
    return PortalPageMatch(
        portal=portal,
        capability=capability,
        page_type=page_type,
        confidence=1,
        matched_signals=["bounded-application-observation/1"],
        page_fingerprint=observation.page_fingerprint,
        requires_user_intervention=(
            capability is PortalCapability.SUBMISSION or has_attestation_control(observation)
        ),
    )
