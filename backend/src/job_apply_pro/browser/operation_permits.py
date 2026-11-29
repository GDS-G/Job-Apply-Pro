"""Internal one-effect authority. Not an HTTP request contract or approval shortcut."""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from job_apply_pro.browser.native_application_operations import (
    NativeUploadProof,
    validate_navigation_action,
)
from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserActionKind,
    BrowserControlKind,
    BrowserObservation,
    BrowserSessionSnapshot,
    VerificationKind,
)
from job_apply_pro.services.application_observation import is_exact_unique_control


class OperationPermitError(ValueError):
    pass


class RuntimeOperationScope(BaseModel):
    """Returned only by a trusted service that rechecks persisted user authority."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    operation_id: str = Field(
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
    )
    purpose: Literal["NATIVE_STEP", "APPLICATION_STARTED", "FINAL_SUBMISSION"] = "NATIVE_STEP"
    application_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    control_key: str = Field(min_length=1)
    source_authority_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    employer_binding_id: str | None = None
    employer_binding_revision: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def paired_binding(self) -> RuntimeOperationScope:
        if (self.employer_binding_id is None) != (self.employer_binding_revision is None):
            raise ValueError("Employer binding identity and revision must be supplied together")
        return self


class RuntimeOperationAuthority(Protocol):
    def validate_runtime_operation(
        self, session: BrowserSessionSnapshot, action: BrowserAction
    ) -> RuntimeOperationScope:
        """Recheck exact action, source/readiness/doc/answer revisions and user grant.

        This must be a read-only revalidation. The runtime owns durable one-use
        dispatch admission keyed by operation_id. No public caller can supply
        an implementation through JSON or set an 'already approved' boolean.
        """
        ...


class WorkerOperationScope(BaseModel):
    """Private worker RPC proof. Contains no raw credentials, document bytes or URL."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    nonce: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    expires_at: float
    session_id: str
    workflow_id: str
    engine: str
    profile_name: str
    allowed_origins: tuple[str, ...]
    browser_context_id: str
    account_context_fingerprint: str
    current_url_fingerprint: str
    page_fingerprint: str
    action_fingerprint: str
    authority: RuntimeOperationScope


def action_fingerprint(action: BrowserAction) -> str:
    return hashlib.sha256(
        json.dumps(action.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def require_exact_control(
    action: BrowserAction,
    observation: BrowserObservation,
    control_key: str,
    *,
    purpose: str = "NATIVE_STEP",
) -> None:
    controls = [c for c in observation.controls if c.control_key == control_key]
    if (
        len(controls) != 1
        or not is_exact_unique_control(controls[0], observation.controls)
        or controls[0].locator != action.locator
        or action.coordinates is not None
        or action.url is not None
        or observation.modals
    ):
        raise OperationPermitError("The exact current native operation control is unavailable")
    control = controls[0]
    if action.kind is BrowserActionKind.CLICK and purpose in {
        "APPLICATION_STARTED",
        "FINAL_SUBMISSION",
    }:
        try:
            if purpose == "APPLICATION_STARTED":
                from job_apply_pro.browser.native_board_launch import validate_launch_action

                validate_launch_action(action, observation, control_key)
            else:
                from job_apply_pro.browser.native_final_submission import validate_final_action

                validate_final_action(action, observation, control_key)
        except ValueError as error:
            raise OperationPermitError("Exact reviewed native action is unavailable") from error
        return
    if purpose != "NATIVE_STEP":
        raise OperationPermitError("Authority purpose does not match a native click")
    if action.kind is BrowserActionKind.CLICK:
        try:
            validate_navigation_action(action, observation, control_key)
        except ValueError as error:
            raise OperationPermitError("Native Next authority is unavailable") from error
        return
    if action.kind is BrowserActionKind.UPLOAD:
        if (
            control.kind is not BrowserControlKind.FILE_UPLOAD
            or control.input_type != "file"
            or action.verification.kind is not VerificationKind.FILE_INPUT_SHA256
            or action.verification.locator != action.locator
            or action.verification.value is None
            or action.file_path is None
            or action.value is not None
        ):
            raise OperationPermitError("Exact native immutable upload proof is required")
        NativeUploadProof.model_validate_json(action.verification.value)
        return
    permitted = {
        BrowserActionKind.FILL: (
            {
                BrowserControlKind.TEXT,
                BrowserControlKind.TEXT_AREA,
                BrowserControlKind.EMAIL,
                BrowserControlKind.TELEPHONE,
                BrowserControlKind.NUMBER,
                BrowserControlKind.DATE,
            },
            VerificationKind.VALUE_EQUALS,
        ),
        BrowserActionKind.SELECT_LABEL: (
            {BrowserControlKind.SELECT},
            VerificationKind.SELECTED_LABEL_EQUALS,
        ),
        BrowserActionKind.CHECK: ({BrowserControlKind.CHECKBOX}, VerificationKind.CHECKED_EQUALS),
        BrowserActionKind.UNCHECK: ({BrowserControlKind.CHECKBOX}, VerificationKind.CHECKED_EQUALS),
    }
    allowed = permitted.get(action.kind)
    if (
        allowed is None
        or control.kind not in allowed[0]
        or action.verification.kind is not allowed[1]
        or action.verification.locator != action.locator
        or control.input_type == "password"
    ):
        raise OperationPermitError("A deterministic supported native operation is required")
    if action.kind in {BrowserActionKind.FILL, BrowserActionKind.SELECT_LABEL}:
        if action.verification.value != action.value or action.value is None:
            raise OperationPermitError("The exact approved value must be verified")
    elif action.verification.value != (
        "true" if action.kind is BrowserActionKind.CHECK else "false"
    ):
        raise OperationPermitError("The exact approved check state must be verified")


def prove_worker_scope(
    proof: WorkerOperationScope,
    action: BrowserAction,
    observation: BrowserObservation,
    *,
    session_id: str,
    workflow_id: str,
    engine: str,
    profile_name: str,
    allowed_origins: set[str],
    private: bool,
) -> None:
    context = observation.authority_context
    if (
        proof.expires_at <= time.time()
        or context is None
        or context.current_url_fingerprint is None
        or proof.session_id != session_id
        or proof.workflow_id != workflow_id
        or proof.engine != engine
        or proof.profile_name != profile_name
        or set(proof.allowed_origins) != allowed_origins
        or observation.origin not in allowed_origins
        or proof.browser_context_id != context.browser_context_id
        or proof.account_context_fingerprint != context.account_context_fingerprint
        or proof.current_url_fingerprint != context.current_url_fingerprint
        or proof.page_fingerprint != observation.page_fingerprint
        or proof.action_fingerprint != action_fingerprint(action)
        or private != (proof.authority.employer_binding_id is not None)
    ):
        raise OperationPermitError("Current operation context differs from its exact authority")
    require_exact_control(
        action, observation, proof.authority.control_key, purpose=proof.authority.purpose
    )


@dataclass(frozen=True, repr=False)
class RuntimeOperationPermit:
    """Non-serializable capability: only the exact issued object can be consumed."""

    token: str


@dataclass(repr=False)
class _PendingOperation:
    permit: RuntimeOperationPermit
    proof: WorkerOperationScope
    authority: RuntimeOperationAuthority


class RuntimeOperationPermits:
    def __init__(self) -> None:
        self._pending: dict[str, _PendingOperation] = {}

    def issue(
        self,
        session: BrowserSessionSnapshot,
        action: BrowserAction,
        authority: RuntimeOperationAuthority,
    ) -> RuntimeOperationPermit:
        observed = session.observation
        if observed is None or observed.authority_context is None:
            raise OperationPermitError("A fresh worker authority observation is required")
        context = observed.authority_context
        if context.current_url_fingerprint is None:
            raise OperationPermitError("A fresh exact URL fingerprint is required")
        scope = authority.validate_runtime_operation(session, action)
        require_exact_control(action, observed, scope.control_key, purpose=scope.purpose)
        permit = RuntimeOperationPermit(secrets.token_urlsafe(32))
        proof = WorkerOperationScope(
            nonce=permit.token,
            expires_at=time.time() + 30,
            session_id=session.id,
            workflow_id=session.workflow_id,
            engine=session.engine.value,
            profile_name=session.profile_name,
            allowed_origins=tuple(sorted(session.allowed_origins)),
            browser_context_id=context.browser_context_id,
            account_context_fingerprint=context.account_context_fingerprint,
            current_url_fingerprint=context.current_url_fingerprint,
            page_fingerprint=observed.page_fingerprint,
            action_fingerprint=action_fingerprint(action),
            authority=scope,
        )
        self._pending = {
            key: value
            for key, value in self._pending.items()
            if value.proof.expires_at > time.time()
        }
        self._pending[permit.token] = _PendingOperation(permit, proof, authority)
        return permit

    def consume(
        self, permit: RuntimeOperationPermit, session: BrowserSessionSnapshot, action: BrowserAction
    ) -> WorkerOperationScope:
        pending = self._pending.pop(permit.token, None)
        if pending is None or pending.permit is not permit or session.observation is None:
            raise OperationPermitError("Operation permit is absent, expired or already consumed")
        proof = pending.proof
        prove_worker_scope(
            proof,
            action,
            session.observation,
            session_id=session.id,
            workflow_id=session.workflow_id,
            engine=session.engine.value,
            profile_name=session.profile_name,
            allowed_origins=set(session.allowed_origins),
            private=session.observation.private_context is not None,
        )
        if pending.authority.validate_runtime_operation(session, action) != proof.authority:
            raise OperationPermitError("Persisted operation authority changed before dispatch")
        return proof
