from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from job_apply_pro.domain.applications import (
    ApplicationFieldExecution,
    ApplicationFieldExecutionApproval,
)
from job_apply_pro.domain.employer_handoff import (
    EmployerDestinationBinding,
    EmployerNativeEffect,
    EmployerNativeStepApproval,
)
from job_apply_pro.domain.greenhouse_form import GreenhouseFormActionApproval
from job_apply_pro.domain.portals import SupervisedPortalRunSnapshot


class FullApplicationStepApproval(BaseModel):
    """One explicitly approved existing operation bound to a current full-form plan."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    application_id: str = Field(min_length=1, max_length=100)
    run_id: str = Field(min_length=1, max_length=100)
    control_key: str = Field(min_length=1, max_length=200)
    action: Literal["REVIEW_FIELD", "REVIEW_DOCUMENT_UPLOAD", "REVIEW_NAVIGATION"]
    review_page_fingerprint: str = Field(min_length=1, max_length=200)
    plan_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    field_approval: ApplicationFieldExecutionApproval | None = None
    greenhouse_approval: GreenhouseFormActionApproval | None = None
    employer_approval: EmployerNativeStepApproval | None = None

    @model_validator(mode="after")
    def require_exact_approval_kind(self) -> "FullApplicationStepApproval":
        if self.action == "REVIEW_FIELD":
            if (
                self.field_approval is None
                or self.greenhouse_approval is not None
                or self.employer_approval is not None
            ):
                raise ValueError("A field step requires only its existing exact field approval")
        elif self.field_approval is not None or (self.greenhouse_approval is None) == (
            self.employer_approval is None
        ):
            raise ValueError(
                "Upload/navigation requires exactly one native employer or Greenhouse approval"
            )
        return self


class FullApplicationStepResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    application_id: str
    run_id: str
    control_key: str
    action: Literal["REVIEW_FIELD", "REVIEW_DOCUMENT_UPLOAD", "REVIEW_NAVIGATION"]
    field_execution: ApplicationFieldExecution | None = None
    run: SupervisedPortalRunSnapshot | None = None
    native_execution: EmployerNativeEffect | None = None
    continuation_binding: EmployerDestinationBinding | None = None
    binding_review_required: bool = False
    operation_verified: bool = False
    capture_required: Literal[True] = True
    notice: str = "Capture the current page and review a new plan before another step."
