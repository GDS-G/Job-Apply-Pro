from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from job_apply_pro.domain.greenhouse_form import GreenhouseFormContractAssessment
from job_apply_pro.domain.portals import PortalKind


class ApplicationRouteMode(StrEnum):
    BOARD_HOSTED = "BOARD_HOSTED"
    FULL_APPLICATION = "FULL_APPLICATION"


class ApplicationRoute(BaseModel):
    """A read-only route recommendation, never navigation or submission authority."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    policy_version: Literal["observed-application-route-v1"] = "observed-application-route-v1"
    source_portal: PortalKind
    target_portal: PortalKind
    application_mode: ApplicationRouteMode
    source_url: str
    source_page_fingerprint: str
    control_key: str
    label: str
    target_url: str
    target_origin: str
    requires_origin_approval: bool
    navigation_authorized: Literal[False] = False
    missing_requirements: list[str]
    route_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")


class FullApplicationAction(StrEnum):
    REVIEW_FIELD = "REVIEW_FIELD"
    REVIEW_DOCUMENT_UPLOAD = "REVIEW_DOCUMENT_UPLOAD"
    REVIEW_NAVIGATION = "REVIEW_NAVIGATION"
    FINAL_SUBMISSION_GATE = "FINAL_SUBMISSION_GATE"
    USER_INTERVENTION = "USER_INTERVENTION"
    OBSERVE_ONLY = "OBSERVE_ONLY"


class FullApplicationControl(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    control_key: str
    label: str
    required: bool
    action: FullApplicationAction
    reason: str


class FullApplicationAssessment(BaseModel):
    """A common read-only plan for long forms, including the Greenhouse contract."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    policy_version: Literal["full-application-plan-v1"] = "full-application-plan-v1"
    portal: PortalKind
    page_type: str
    page_fingerprint: str
    origin: str
    supported: bool
    controls: list[FullApplicationControl]
    required_control_count: int
    satisfied_required_count: int
    ready_to_advance: bool
    navigation_control_key: str | None
    final_submission_control_key: str | None
    missing_requirements: list[str]
    execution_authorized: Literal[False] = False
    greenhouse_form: GreenhouseFormContractAssessment | None = None
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
