"""Shared, bounded long-form planning. This module never executes browser actions."""

import re
from collections.abc import Iterable

from job_apply_pro.domain.application_routing import (
    FullApplicationAction,
    FullApplicationAssessment,
    FullApplicationControl,
)
from job_apply_pro.domain.browser import (
    BrowserControlKind,
    BrowserObservation,
    BrowserObservedControl,
)
from job_apply_pro.domain.greenhouse_form import GreenhouseFormContractAssessment
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.portals.application_routing import (
    ApplicationRoutingError,
    application_url,
    portal_for_url,
    route_fingerprint,
)
from job_apply_pro.services.application_observation import (
    has_attestation_control,
    infer_application_page_type,
    is_exact_unique_control,
)
from job_apply_pro.services.greenhouse_form import GreenhouseFormContractService

_STAGES = {"APPLICATION_FORM", "DOCUMENT_UPLOAD", "QUESTIONNAIRE", "SUBMISSION_REVIEW"}
_INTERVENTIONS = {"LOGIN", "MFA", "CAPTCHA", "ASSESSMENT"}
_NATIVE_FIELDS = {
    BrowserControlKind.TEXT,
    BrowserControlKind.TEXT_AREA,
    BrowserControlKind.EMAIL,
    BrowserControlKind.TELEPHONE,
    BrowserControlKind.NUMBER,
    BrowserControlKind.DATE,
    BrowserControlKind.SELECT,
    BrowserControlKind.RADIO_GROUP,
    BrowserControlKind.CHECKBOX,
}
_NEXT = re.compile(r"^(?:next|continue|review(?: application)?|save(?: and)? continue)$", re.I)
_SUBMIT = re.compile(r"^(?:submit(?: application)?|send application|apply now)$", re.I)
_CHALLENGE = re.compile(
    r"(?:captcha|verify (?:you are|you're) human|security check|verification code)", re.I
)


def _label(control: BrowserObservedControl) -> str:
    return (
        control.label
        or control.group_label
        or control.text
        or control.field_name
        or control.kind.value
    ).strip()[:300]


def _field(
    control: BrowserObservedControl, observation: BrowserObservation
) -> FullApplicationControl:
    action = FullApplicationAction.USER_INTERVENTION
    reason = "Review an unsupported, sensitive, repeated, hidden, or unavailable control manually."
    if is_exact_unique_control(control, observation.controls) and control.input_type != "password":
        satisfied = (
            control.required
            and control.native_required
            and control.will_validate
            and control.constraint_satisfied
            and not control.accessible_invalid
            and not observation.validation_errors
        )
        if satisfied and (
            control.kind in _NATIVE_FIELDS
            or (control.kind is BrowserControlKind.FILE_UPLOAD and observation.upload_status)
        ):
            action = FullApplicationAction.OBSERVE_ONLY
            reason = "Native required constraint is valid; this is not proof of semantic accuracy."
        elif control.kind is BrowserControlKind.FILE_UPLOAD:
            action = FullApplicationAction.REVIEW_DOCUMENT_UPLOAD
            reason = (
                "Bind the exact selected document, current control, and verified upload result."
            )
        elif control.kind in _NATIVE_FIELDS:
            action = FullApplicationAction.REVIEW_FIELD
            reason = (
                "Use a source-backed reviewed answer and exact field binding; never guess a value."
            )
    return FullApplicationControl(
        control_key=control.control_key,
        label=_label(control),
        required=control.required,
        action=action,
        reason=reason,
    )


class FullApplicationService:
    """Plan all configured portals through one interface without widening any execution gate."""

    def assess(
        self,
        portal: PortalKind,
        observation: BrowserObservation,
        *,
        approved_origins: Iterable[str],
    ) -> FullApplicationAssessment:
        _, origin = application_url(observation.url)
        if (
            origin != observation.origin
            or origin not in set(approved_origins)
            or portal_for_url(observation.url) is not portal
        ):
            raise ApplicationRoutingError("Full form must match the exact approved portal origin")
        return self.assess_observation(portal, observation)

    def assess_observation(
        self,
        portal: PortalKind,
        observation: BrowserObservation,
    ) -> FullApplicationAssessment:
        """Pure structural assessment, never origin admission or execution authority.

        Runtime consumers must independently bind session/profile/origins, source
        identity and approvals. The public preview continues to use assess().
        """
        origin = observation.origin
        missing: list[str] = []
        controls: list[FullApplicationControl] = []
        greenhouse: GreenhouseFormContractAssessment | None = None
        page_type = infer_application_page_type(observation)
        supported = page_type in _STAGES
        navigation_key: str | None = None
        submit_key: str | None = None
        ready = False
        blocked = (
            observation.page_type in _INTERVENTIONS
            or observation.modals
            or _CHALLENGE.search(observation.visible_text)
            or any(control.input_type == "password" for control in observation.controls)
        )
        keys = [control.control_key for control in observation.controls]
        if len(keys) != len(set(keys)):
            blocked = True
            missing.append("Capture unique control identities before reviewing form actions.")
        if blocked:
            supported = False
            missing.append(
                "Complete the login, challenge, assessment, or obstructing dialog manually."
            )
        elif not supported:
            missing.append(
                "Capture a recognized application, documents, questionnaire, or review page."
            )
        elif portal is PortalKind.GREENHOUSE:
            greenhouse = GreenhouseFormContractService().assess(observation)
            controls = [
                FullApplicationControl(
                    control_key=item.control_key,
                    label=item.label,
                    required=item.required,
                    action=FullApplicationAction(item.action.value),
                    reason=item.reason,
                )
                for item in greenhouse.controls
            ]
            navigation_key = greenhouse.navigation_control_key
            candidate = next(
                (item for item in observation.controls if item.control_key == navigation_key), None
            )
            if (
                candidate is None
                or not is_exact_unique_control(candidate, observation.controls)
                or candidate.input_type == "submit"
            ):
                navigation_key = None
            ready = (
                greenhouse.ready_to_advance
                and navigation_key is not None
                and not observation.validation_errors
            )
            final_keys = [
                item.control_key
                for item in controls
                if item.action is FullApplicationAction.FINAL_SUBMISSION_GATE
            ]
            submit_key = final_keys[0] if len(final_keys) == 1 else None
        else:
            controls = [
                _field(control, observation)
                for control in observation.controls
                if control.kind not in {BrowserControlKind.BUTTON, BrowserControlKind.LINK}
                and (control.visible or control.required)
            ]
            navigation = [
                control
                for control in observation.controls
                if control.kind is BrowserControlKind.BUTTON
                and is_exact_unique_control(control, observation.controls)
                and control.input_type != "submit"
                and _NEXT.fullmatch(_label(control))
            ]
            final = [
                control
                for control in observation.controls
                if control.kind is BrowserControlKind.BUTTON
                and is_exact_unique_control(control, observation.controls)
                and _SUBMIT.fullmatch(_label(control))
            ]
            if page_type != "SUBMISSION_REVIEW" and len(navigation) == 1:
                navigation_key = navigation[0].control_key
                controls.append(
                    FullApplicationControl(
                        control_key=navigation_key,
                        label=_label(navigation[0]),
                        required=False,
                        action=FullApplicationAction.REVIEW_NAVIGATION,
                        reason="Revalidate the page and verify a recognized next stage.",
                    )
                )
            if len(final) == 1:
                submit_key = final[0].control_key
                controls.append(
                    FullApplicationControl(
                        control_key=submit_key,
                        label=_label(final[0]),
                        required=False,
                        action=FullApplicationAction.FINAL_SUBMISSION_GATE,
                        reason="Final submission requires separate review and confirmation.",
                    )
                )
            required = [control for control in controls if control.required]
            ready = (
                navigation_key is not None
                and not observation.validation_errors
                and all(item.action is FullApplicationAction.OBSERVE_ONLY for item in required)
            )
        if has_attestation_control(observation):
            ready = False
            missing.append("Legal attestations and signatures require visible user handling.")
        hidden_required = any(
            control.required and not control.visible for control in observation.controls
        )
        if hidden_required:
            ready = False
            missing.append("Resolve hidden required controls before advancing.")
        if observation.validation_errors:
            missing.append("Resolve the currently observed validation errors before advancing.")
        for action, message in (
            (
                FullApplicationAction.REVIEW_FIELD,
                "Review source-backed answers and bind the pending fields.",
            ),
            (
                FullApplicationAction.REVIEW_DOCUMENT_UPLOAD,
                "Review the immutable document and upload control.",
            ),
            (
                FullApplicationAction.USER_INTERVENTION,
                "Resolve unsupported or sensitive controls manually.",
            ),
            (
                FullApplicationAction.FINAL_SUBMISSION_GATE,
                "Complete the separate final-submission approval gate.",
            ),
        ):
            if any(control.action is action for control in controls):
                missing.append(message)
        if supported and navigation_key is None and submit_key is None:
            missing.append("No unique supported forward or final control was observed.")
        missing.append(
            "This plan does not authorize execution or establish live provider compatibility."
        )
        payload: dict[str, object] = {
            "policy_version": "full-application-plan-v1",
            "portal": portal.value,
            "page_type": page_type,
            "page_fingerprint": observation.page_fingerprint,
            "origin": origin,
            "supported": supported,
            "controls": [control.model_dump(mode="json") for control in controls],
            "required_control_count": sum(control.required for control in controls),
            "satisfied_required_count": sum(
                control.required and control.action is FullApplicationAction.OBSERVE_ONLY
                for control in controls
            ),
            "ready_to_advance": ready,
            "navigation_control_key": navigation_key,
            "final_submission_control_key": submit_key,
            "missing_requirements": missing,
            "execution_authorized": False,
            "greenhouse_form": greenhouse.model_dump(mode="json") if greenhouse else None,
        }
        return FullApplicationAssessment.model_validate(
            payload | {"review_fingerprint": route_fingerprint(payload)}
        )
