"""Bounded native upload/Next proofs, reusable by native approval and grant execution."""

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserActionKind,
    BrowserObservation,
    BrowserPermission,
    BrowserVerification,
    ConfirmationState,
    SemanticLocator,
    VerificationKind,
)
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.services.application_observation import infer_application_page_type
from job_apply_pro.services.full_application import FullApplicationService


class NativeOperationError(ValueError):
    pass


class NativeUploadProof(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    name: str = Field(min_length=1, max_length=255)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    size: int = Field(gt=0, le=25 * 1024 * 1024)


class NativeNavigationProof(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    source_page_fingerprint: str = Field(min_length=1, max_length=200)
    source_structure_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_stage: str
    origin: str


_STAGES = {"APPLICATION_FORM": 1, "DOCUMENT_UPLOAD": 2, "QUESTIONNAIRE": 3, "SUBMISSION_REVIEW": 4}


def structure_fingerprint(observation: BrowserObservation) -> str:
    # Values, validation state and ephemeral IDs cannot alone prove a Next transition.
    data = {
        "headings": [(h.level, h.text) for h in observation.headings],
        "controls": [
            (
                c.kind.value,
                c.label,
                c.group_label,
                c.input_type,
                c.locator.model_dump(mode="json") if c.locator else None,
            )
            for c in observation.controls
            if c.visible
        ],
    }
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def navigation_proof(observation: BrowserObservation) -> NativeNavigationProof:
    stage = infer_application_page_type(observation)
    if stage not in _STAGES or stage == "SUBMISSION_REVIEW":
        raise NativeOperationError("A recognized non-final application stage is required")
    return NativeNavigationProof(
        source_page_fingerprint=observation.page_fingerprint,
        source_structure_fingerprint=structure_fingerprint(observation),
        source_stage=stage,
        origin=observation.origin,
    )


def validate_navigation_action(
    action: BrowserAction, observation: BrowserObservation, control_key: str
) -> None:
    plan = FullApplicationService().assess_observation(PortalKind.COMPANY_CAREERS, observation)
    if (
        not plan.supported
        or not plan.ready_to_advance
        or plan.navigation_control_key != control_key
        or action.kind is not BrowserActionKind.CLICK
        or action.verification.kind is not VerificationKind.APPLICATION_STAGE_ADVANCED
        or action.verification.value is None
        or action.file_path is not None
        or action.value is not None
        or NativeNavigationProof.model_validate_json(action.verification.value)
        != navigation_proof(observation)
    ):
        raise NativeOperationError("Only the exact ready non-final application Next is supported")


def verify_navigation(proof: NativeNavigationProof, after: BrowserObservation) -> bool:
    stage = infer_application_page_type(after)
    return bool(
        proof.source_stage in _STAGES
        and proof.source_stage != "SUBMISSION_REVIEW"
        and stage in _STAGES
        and _STAGES[stage] >= _STAGES[proof.source_stage]
        and after.origin == proof.origin
        and not after.validation_errors
        and not after.modals
        and after.page_fingerprint != proof.source_page_fingerprint
        and structure_fingerprint(after) != proof.source_structure_fingerprint
    )


def build_navigation_action(observation: BrowserObservation, control_key: str) -> BrowserAction:
    matches = [c for c in observation.controls if c.control_key == control_key]
    if len(matches) != 1 or matches[0].locator is None:
        raise NativeOperationError("An exact native Next control is required")
    action = BrowserAction(
        kind=BrowserActionKind.CLICK,
        locator=matches[0].locator,
        intended_result="Advance one explicitly authorized native application stage",
        preconditions=[
            BrowserVerification(kind=VerificationKind.LOCATOR_VISIBLE, locator=matches[0].locator)
        ],
        verification=BrowserVerification(
            kind=VerificationKind.APPLICATION_STAGE_ADVANCED,
            value=navigation_proof(observation).model_dump_json(),
        ),
        permission=BrowserPermission.ELEVATED,
        confirmation=ConfirmationState.CONFIRMED,
    )
    validate_navigation_action(action, observation, control_key)
    return action


def build_upload_action(
    locator: SemanticLocator, path: Path, proof: NativeUploadProof
) -> BrowserAction:
    if path.name != proof.name:
        raise NativeOperationError("Staged upload name must match the reviewed document")
    return BrowserAction(
        kind=BrowserActionKind.UPLOAD,
        locator=locator,
        file_path=str(path),
        intended_result="Upload one explicitly authorized immutable application document",
        preconditions=[BrowserVerification(kind=VerificationKind.LOCATOR_VISIBLE, locator=locator)],
        verification=BrowserVerification(
            kind=VerificationKind.FILE_INPUT_SHA256, locator=locator, value=proof.model_dump_json()
        ),
        permission=BrowserPermission.ELEVATED,
        confirmation=ConfirmationState.CONFIRMED,
        sensitive_value=True,
    )
