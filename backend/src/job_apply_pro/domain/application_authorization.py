"""Explicit per-application authority and single-use effect receipts. No answers in metadata."""

import hashlib
import json
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from job_apply_pro.domain.recurring_workflows import require_aware


def authority_fingerprint(payload: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


class AuthorityModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ApprovedAnswerPin(AuthorityModel):
    answer_id: str = Field(min_length=1, max_length=100)
    revision: int = Field(ge=1)
    content_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    canonical_field: str = Field(min_length=1, max_length=160)
    question_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")


class ApplicationAuthorityContext(AuthorityModel):
    application_id: str = Field(min_length=1, max_length=100)
    profile_id: str = Field(min_length=1, max_length=100)
    workflow_id: str = Field(min_length=1, max_length=100)
    job_id: str = Field(min_length=1, max_length=100)
    run_id: str = Field(min_length=1, max_length=100)
    browser_session_id: str = Field(min_length=1, max_length=100)
    portal: str = Field(min_length=1, max_length=80)
    profile_name: str = Field(min_length=1, max_length=100)
    engine: Literal["chromium", "chrome", "msedge"]
    origin: str = Field(max_length=500)
    browser_context_id: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    account_context_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    current_url_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    readiness_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    evidence_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    document_version_id: str | None = Field(default=None, min_length=1, max_length=100)
    document_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    destination_binding_id: str | None = Field(default=None, min_length=1, max_length=100)
    destination_binding_revision: int | None = Field(default=None, ge=1)
    answers: tuple[ApprovedAnswerPin, ...] = Field(min_length=1, max_length=100)

    @field_validator("origin")
    @classmethod
    def exact_origin(cls, value: str) -> str:
        p = urlsplit(value)
        if (
            p.scheme != "https"
            or not p.hostname
            or p.username
            or p.password
            or p.port not in {None, 443}
            or p.path
            or p.query
            or p.fragment
            or value != f"https://{p.hostname}"
        ):
            raise ValueError("Authority requires one exact HTTPS origin")
        return value

    @model_validator(mode="after")
    def consistent_pins(self) -> "ApplicationAuthorityContext":
        if len({a.answer_id for a in self.answers}) != len(self.answers):
            raise ValueError("Answer identities must be unique")
        if bool(self.document_version_id) != bool(self.document_sha256):
            raise ValueError("Document identity and content must be pinned together")
        if bool(self.destination_binding_id) != bool(self.destination_binding_revision):
            raise ValueError("Destination binding identity and revision must be pinned together")
        return self

    @property
    def fingerprint(self) -> str:
        return authority_fingerprint(self.model_dump(mode="json"))


class ApplicationAuthorizationRequest(AuthorityModel):
    expected_context_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    expires_at: datetime
    max_steps: int = Field(default=40, ge=1, le=100)
    max_navigation_steps: int = Field(default=10, ge=0, le=20)
    max_run_seconds: int = Field(default=600, ge=1, le=3600)
    final_submission: Literal["SEPARATE_REVIEW_REQUIRED"] = "SEPARATE_REVIEW_REQUIRED"
    confirmation_phrase: Literal["AUTHORIZE THIS APPLICATION"]

    _aware_expiry = field_validator("expires_at")(require_aware)


class ApplicationNavigationContinuation(AuthorityModel):
    """Bounded derived scope, never a replacement for the original user approval."""

    prior_revision: int = Field(ge=1, le=20)
    receipt_id: str = Field(min_length=1, max_length=100)
    browser_action_id: str = Field(min_length=1, max_length=100)
    action_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    from_context_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    from_page_fingerprint: str = Field(pattern=r"^[a-f0-9]{32}$")
    to_page_fingerprint: str = Field(pattern=r"^[a-f0-9]{32}$")
    current_url_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    destination_binding_revision: int | None = Field(default=None, ge=1)

    def derive(self, before: ApplicationAuthorityContext) -> ApplicationAuthorityContext:
        if self.from_context_fingerprint != before.fingerprint:
            raise ValueError("Continuation must reference the exact prior effective context")
        expected = (
            before.destination_binding_revision + 1
            if before.destination_binding_revision is not None
            else None
        )
        if self.destination_binding_revision != expected:
            raise ValueError("Continuation may advance only the same employer binding once")
        if self.from_page_fingerprint == self.to_page_fingerprint:
            raise ValueError("Continuation requires a changed native application stage")
        return ApplicationAuthorityContext.model_validate(
            before.model_dump()
            | {
                "current_url_fingerprint": self.current_url_fingerprint,
                "destination_binding_revision": self.destination_binding_revision,
            }
        )


class ApplicationAuthorization(AuthorityModel):
    id: str = Field(min_length=1, max_length=100)
    revision: int = Field(ge=1)
    status: Literal["ACTIVE", "REVOKED", "COMPLETED"]
    context: ApplicationAuthorityContext
    request: ApplicationAuthorizationRequest
    issued_at: datetime
    updated_at: datetime
    continuations: tuple[ApplicationNavigationContinuation, ...] = Field(default=(), max_length=20)

    _aware_times = field_validator("issued_at", "updated_at")(require_aware)

    @model_validator(mode="after")
    def bounded(self) -> "ApplicationAuthorization":
        if self.context.fingerprint != self.request.expected_context_fingerprint:
            raise ValueError("Reviewed application context changed")
        if not self.issued_at < self.request.expires_at <= self.issued_at + timedelta(days=7):
            raise ValueError("Application authority expiry must be within seven days")
        if self.updated_at < self.issued_at:
            raise ValueError("Authority update predates issue")
        if len(self.continuations) > self.request.max_navigation_steps:
            raise ValueError("Continuation exceeds the original navigation budget")
        expected_revision = len(self.continuations) + (1 if self.status == "ACTIVE" else 2)
        if self.revision != expected_revision:
            raise ValueError("Authority revision must match its bounded continuation history")
        if len({item.receipt_id for item in self.continuations}) != len(self.continuations):
            raise ValueError("A navigation receipt cannot be reused")
        if len({item.browser_action_id for item in self.continuations}) != len(self.continuations):
            raise ValueError("A native action cannot be reused")
        context = self.context
        for index, item in enumerate(self.continuations, start=1):
            if item.prior_revision != index:
                raise ValueError("Continuation revisions must be contiguous")
            context = item.derive(context)
        return self

    @property
    def effective_context(self) -> ApplicationAuthorityContext:
        context = self.context
        for item in self.continuations:
            context = item.derive(context)
        return context


class AuthorizedApplicationAction(StrEnum):
    FIELD = "FIELD"
    DOCUMENT_UPLOAD = "DOCUMENT_UPLOAD"
    NAVIGATE = "NAVIGATE"


class ApplicationStepPlan(AuthorityModel):
    action: AuthorizedApplicationAction
    page_fingerprint: str = Field(pattern=r"^[a-f0-9]{32}$")
    plan_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    control_key: str = Field(min_length=1, max_length=200)
    answer_id: str | None = Field(default=None, min_length=1, max_length=100)
    answer_revision: int | None = Field(default=None, ge=1)
    answer_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    binding_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    document_version_id: str | None = Field(default=None, min_length=1, max_length=100)
    document_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def exact_effect(self) -> "ApplicationStepPlan":
        answer_fields = (
            self.answer_id,
            self.answer_revision,
            self.answer_fingerprint,
            self.binding_fingerprint,
        )
        document_fields = (self.document_version_id, self.document_sha256)
        if self.action is AuthorizedApplicationAction.FIELD:
            if not all(answer_fields) or any(document_fields):
                raise ValueError("Field plan requires one exact reviewed answer and binding")
        elif self.action is AuthorizedApplicationAction.DOCUMENT_UPLOAD:
            if not all(document_fields) or any(answer_fields):
                raise ValueError("Upload plan requires only an exact immutable document")
        elif any(answer_fields) or any(document_fields):
            raise ValueError("Navigation cannot carry answers or documents")
        return self

    @property
    def operation_key(self) -> str:
        # A recreated binding, answer revision or refreshed preview cannot repeat
        # an attempted control on the same structural page under this authority.
        return authority_fingerprint(
            {
                "page": self.page_fingerprint,
                "control": self.control_key,
                "action": self.action.value,
            }
        )


class ApplicationStepReceipt(AuthorityModel):
    id: str = Field(min_length=1, max_length=100)
    authorization_id: str = Field(min_length=1, max_length=100)
    authorization_revision: int = Field(ge=1)
    sequence: int = Field(ge=1, le=100)
    plan: ApplicationStepPlan
    context_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    state: Literal["ADMITTED", "DISPATCHING", "VERIFIED", "BLOCKED", "UNCERTAIN"]
    issued_at: datetime
    updated_at: datetime
    result_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")

    _aware_times = field_validator("issued_at", "updated_at")(require_aware)

    @model_validator(mode="after")
    def result_identity(self) -> "ApplicationStepReceipt":
        if self.state == "VERIFIED" and self.result_fingerprint is None:
            raise ValueError("Verified effect requires exact evidence identity")
        if self.state != "VERIFIED" and self.result_fingerprint is not None:
            raise ValueError("Unverified effect cannot have verified evidence")
        if self.updated_at < self.issued_at:
            raise ValueError("Step update predates admission")
        return self


class ApplicationAuthorityPreviewRequest(AuthorityModel):
    run_id: str = Field(min_length=1, max_length=100)
    answer_ids: tuple[str, ...] = Field(min_length=1, max_length=100)
    destination_binding_id: str | None = Field(default=None, min_length=1, max_length=100)
    destination_binding_revision: int | None = Field(default=None, ge=1)


class ApplicationAuthorityApproval(ApplicationAuthorityPreviewRequest):
    authorization: ApplicationAuthorizationRequest


class ApplicationAuthorityRevisionRequest(AuthorityModel):
    expected_revision: int = Field(ge=1)
