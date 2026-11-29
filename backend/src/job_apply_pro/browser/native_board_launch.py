"""Exact non-final saved-board launch proof. Never a submission or origin grant."""

from pydantic import BaseModel, ConfigDict, Field

from job_apply_pro.domain.board_adapters import (
    BoardApplicationMode,
    BoardDisposition,
    BoardJobIdentity,
    BoardStage,
)
from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserActionKind,
    BrowserControlKind,
    BrowserObservation,
    BrowserPermission,
    BrowserVerification,
    ConfirmationState,
    VerificationKind,
)
from job_apply_pro.portals.board_adapters import BoardAdapter
from job_apply_pro.services.application_observation import (
    has_attestation_control,
    is_exact_unique_control,
)


class BoardLaunchProof(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    job: BoardJobIdentity
    source_page_fingerprint: str = Field(min_length=1, max_length=200)
    origin: str = Field(min_length=1, max_length=500)


def launch_control(observation: BrowserObservation, job: BoardJobIdentity) -> str:
    assessment = BoardAdapter(job.portal).assess(observation, expected_job=job)
    if (
        assessment.job != job
        or assessment.stage is not BoardStage.JOB_DETAIL
        or assessment.disposition is not BoardDisposition.PLAN_AVAILABLE
        or observation.modals
        or observation.validation_errors
        or has_attestation_control(observation)
    ):
        raise ValueError("An exact safe saved-board job detail is required")
    routes = [
        r
        for r in assessment.launch_routes
        if r.mode is not BoardApplicationMode.EMPLOYER_HANDOFF
        and r.target_origin in {None, observation.origin}
    ]
    if len(routes) != 1:
        raise ValueError("Exactly one same-board non-final launch route is required")
    route = routes[0]
    controls = [c for c in observation.controls if c.control_key == route.control_key]
    if len(controls) != 1 or not is_exact_unique_control(controls[0], observation.controls):
        raise ValueError("Launch control is missing or ambiguous")
    control = controls[0]
    if control.kind not in {BrowserControlKind.BUTTON, BrowserControlKind.LINK}:
        raise ValueError("Only native button or link launch controls are supported")
    # A link must retain the exact board job identity. Raw/private employer hrefs
    # continue through the separate opaque handoff and are never used here.
    if route.target_url and BoardAdapter(job.portal).identify_job(route.target_url) != job:
        raise ValueError("Launch link does not retain the saved job identity")
    return route.control_key


def build_launch_action(observation: BrowserObservation, job: BoardJobIdentity) -> BrowserAction:
    key = launch_control(observation, job)
    control = next(c for c in observation.controls if c.control_key == key)
    proof = BoardLaunchProof(
        job=job, origin=observation.origin, source_page_fingerprint=observation.page_fingerprint
    )
    return BrowserAction(
        kind=BrowserActionKind.CLICK,
        locator=control.locator,
        intended_result="Open one reviewed same-job application form without submitting",
        verification=BrowserVerification(
            kind=VerificationKind.APPLICATION_STARTED, value=proof.model_dump_json()
        ),
        permission=BrowserPermission.ELEVATED,
        confirmation=ConfirmationState.CONFIRMED,
    )


def validate_launch_action(
    action: BrowserAction, observation: BrowserObservation, control_key: str
) -> None:
    if (
        action.kind is not BrowserActionKind.CLICK
        or action.verification.kind is not VerificationKind.APPLICATION_STARTED
        or action.verification.value is None
        or len(action.verification.value) > 2000
        or action.permission is not BrowserPermission.ELEVATED
        or action.confirmation is not ConfirmationState.CONFIRMED
        or action.value is not None
        or action.file_path is not None
        or action.coordinates is not None
        or action.url is not None
    ):
        raise ValueError("Exact bounded launch proof is required")
    proof = BoardLaunchProof.model_validate_json(action.verification.value)
    key = launch_control(observation, proof.job)
    control = next(c for c in observation.controls if c.control_key == key)
    if (
        key != control_key
        or action.locator != control.locator
        or proof.origin != observation.origin
        or proof.source_page_fingerprint != observation.page_fingerprint
    ):
        raise ValueError("Launch proof differs from the current job control")


def verify_application_started(
    before: BrowserObservation, after: BrowserObservation, rule: BrowserVerification
) -> bool:
    try:
        if rule.kind is not VerificationKind.APPLICATION_STARTED or rule.value is None:
            return False
        proof = BoardLaunchProof.model_validate_json(rule.value)
        launch_control(before, proof.job)
        result = BoardAdapter(proof.job.portal).assess(after, expected_job=proof.job)
        return bool(
            before.authority_context is not None
            and after.authority_context is not None
            and before.authority_context.browser_context_id
            == after.authority_context.browser_context_id
            and before.authority_context.account_context_fingerprint
            == after.authority_context.account_context_fingerprint
            and proof.source_page_fingerprint == before.page_fingerprint
            and proof.origin == before.origin == after.origin
            and after.page_fingerprint != before.page_fingerprint
            and result.job == proof.job
            and result.stage in {BoardStage.APPLICATION, BoardStage.DOCUMENTS, BoardStage.QUESTIONS}
            and result.disposition is BoardDisposition.PLAN_AVAILABLE
            and result.form is not None
            and not result.form.intervention_control_keys
            and not result.form.submission_control_key
            and not after.modals
            and not after.validation_errors
            and not has_attestation_control(after)
        )
    except ValueError:
        return False
