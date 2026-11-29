"""Review contracts. Opaque destinations do not themselves authorize any action."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from job_apply_pro.domain.browser import BrowserObservedTarget


class EmployerReviewModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    @model_validator(mode="after")
    def aware_consistent_timestamps(self) -> "EmployerReviewModel":
        for field_name in ("created_at", "updated_at", "expires_at"):
            value = getattr(self, field_name, None)
            if isinstance(value, datetime) and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError("Employer authority timestamps require an explicit UTC offset")
        created = getattr(self, "created_at", None)
        updated = getattr(self, "updated_at", None)
        expires = getattr(self, "expires_at", None)
        if isinstance(created, datetime):
            if isinstance(updated, datetime) and updated < created:
                raise ValueError("Employer authority update predates creation")
            if isinstance(expires, datetime) and expires <= created:
                raise ValueError("Employer authority expiry must follow creation")
        return self


class EmployerSourceContext(EmployerReviewModel):
    application_id: str
    job_id: str
    profile_id: str
    workflow_id: str
    source_workflow_id: str
    source_run_id: str
    source_session_id: str
    source_fingerprint: str
    readiness_fingerprint: str
    claims_fingerprint: str
    document_version_id: str
    document_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class EmployerHandoffAdmission(EmployerReviewModel):
    id: str
    context: EmployerSourceContext
    target: BrowserObservedTarget
    control_key: str
    source_page_fingerprint: str
    target_profile_name: str
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    state: Literal["PREPARED", "LAUNCHING", "LAUNCHED", "UNCERTAIN", "REVOKED"]
    target_session_id: str | None = None
    created_at: datetime
    updated_at: datetime
    expires_at: datetime


class EmployerHandoffApproval(EmployerReviewModel):
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    approved_target_origin: str
    confirmation_phrase: Literal["OPEN REVIEWED EMPLOYER DESTINATION"]


class EmployerJobIdentity(EmployerReviewModel):
    evidence_kind: Literal["STRUCTURED_POSTING", "EXPLICIT_REVIEW"]
    employer: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    job_identifier: str = Field(min_length=1, max_length=200)
    evidence_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")


class EmployerBindingContinuation(EmployerReviewModel):
    prior_revision: int = Field(ge=1)
    browser_action_id: str
    action_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    from_url_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    from_page_fingerprint: str


class EmployerDestinationBinding(EmployerReviewModel):
    id: str
    revision: int = Field(ge=1)
    status: Literal["PREPARED", "ACTIVE", "REVOKED"]
    admission_id: str
    context: EmployerSourceContext
    run_id: str
    browser_session_id: str
    continuation: EmployerBindingContinuation | None = None
    destination_origin: str
    destination_url_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    destination_target_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    identity: EmployerJobIdentity
    account_context_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    browser_context_id: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    observation_sequence: int = Field(ge=1)
    page_fingerprint: str
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def continuation_precedes_head(self) -> "EmployerDestinationBinding":
        if self.continuation is not None and self.continuation.prior_revision >= self.revision:
            raise ValueError("Verified continuation must follow its prior binding revision")
        return self


class EmployerBindingApproval(EmployerReviewModel):
    expected_revision: int = Field(ge=1)
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["BIND REVIEWED EMPLOYER JOB"]


class EmployerBindingRevocation(EmployerReviewModel):
    expected_revision: int = Field(ge=1)
    confirmation_phrase: Literal["REVOKE EMPLOYER JOB BINDING"]


class EmployerHandoffPreviewRequest(EmployerReviewModel):
    run_id: str
    control_key: str
    expected_page_fingerprint: str


class EmployerIdentityReviewRequest(EmployerReviewModel):
    run_id: str
    expected_page_fingerprint: str
    evidence_kind: Literal["STRUCTURED_POSTING", "EXPLICIT_REVIEW"]
    employer: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    job_identifier: str = Field(min_length=1, max_length=200)


class EmployerHandoffState(EmployerReviewModel):
    application_id: str
    admissions: list[EmployerHandoffAdmission]
    bindings: list[EmployerDestinationBinding]
    read_only: Literal[True] = True


class EmployerNativeStepApproval(EmployerReviewModel):
    binding_id: str
    expected_binding_revision: int = Field(ge=1)
    document_version_id: str | None = None
    document_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["EXECUTE REVIEWED EMPLOYER STEP"]


class EmployerNativeEffect(EmployerReviewModel):
    browser_action_id: str
    browser_session_id: str
    action_kind: Literal["UPLOAD", "CLICK"]
    verification_kind: Literal["FILE_INPUT_SHA256", "APPLICATION_STAGE_ADVANCED"]
    control_key: str
    before_fingerprint: str
    after_fingerprint: str
    verified: bool
    error: str | None = None
