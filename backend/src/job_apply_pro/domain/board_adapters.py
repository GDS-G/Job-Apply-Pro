"""Read-only board plans. These models grant no browser or submission authority."""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from job_apply_pro.domain.portals import PortalJobPosting, PortalKind


class BoardStage(StrEnum):
    SEARCH = "SEARCH"
    JOB_DETAIL = "JOB_DETAIL"
    APPLICATION = "APPLICATION"
    DOCUMENTS = "DOCUMENTS"
    QUESTIONS = "QUESTIONS"
    REVIEW = "REVIEW"
    CONFIRMATION = "CONFIRMATION"
    INTERVENTION = "INTERVENTION"
    UNSUPPORTED = "UNSUPPORTED"


class BoardDisposition(StrEnum):
    READ_ONLY = "READ_ONLY"
    PLAN_AVAILABLE = "PLAN_AVAILABLE"
    HANDOFF_REQUIRED = "HANDOFF_REQUIRED"
    USER_INTERVENTION = "USER_INTERVENTION"
    FINAL_SUBMISSION_GATE = "FINAL_SUBMISSION_GATE"
    CONFIRMATION_UNVERIFIED = "CONFIRMATION_UNVERIFIED"
    UNSUPPORTED = "UNSUPPORTED"


class BoardApplicationMode(StrEnum):
    QUICK_APPLY = "QUICK_APPLY"
    FULL_APPLICATION = "FULL_APPLICATION"
    EMPLOYER_HANDOFF = "EMPLOYER_HANDOFF"


class BoardJobIdentity(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    portal: PortalKind
    external_id: str = Field(min_length=1, max_length=200)
    canonical_url: str = Field(min_length=1, max_length=2_000)


class BoardLaunchRoute(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    control_key: str = Field(min_length=1, max_length=200)
    label: str = Field(min_length=1, max_length=300)
    mode: BoardApplicationMode
    target_url: str | None = Field(default=None, max_length=2_000)
    target_origin: str | None = Field(default=None, max_length=500)
    requires_origin_review: bool = True


class BoardFormPlan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    field_control_keys: list[str] = Field(default_factory=list, max_length=100)
    upload_control_keys: list[str] = Field(default_factory=list, max_length=100)
    intervention_control_keys: list[str] = Field(default_factory=list, max_length=100)
    unsatisfied_required_control_keys: list[str] = Field(default_factory=list, max_length=100)
    navigation_control_key: str | None = None
    submission_control_key: str | None = None
    ready_for_reviewed_navigation: bool = False
    # This assessment is not a qualification, data-sharing, or submission approval.
    submission_authorized: Literal[False] = False


class BoardAdapterAssessment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    policy_version: Literal["board-observation-plan/1"] = "board-observation-plan/1"
    portal: PortalKind
    source_url: str = Field(min_length=1, max_length=2_000)
    source_origin: str = Field(min_length=1, max_length=500)
    page_fingerprint: str = Field(min_length=1, max_length=200)
    stage: BoardStage
    disposition: BoardDisposition
    job: BoardJobIdentity | None = None
    posting: PortalJobPosting | None = None
    launch_routes: list[BoardLaunchRoute] = Field(default_factory=list, max_length=100)
    form: BoardFormPlan | None = None
    reasons: list[str] = Field(default_factory=list, max_length=100)
    assessment_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    production_validated: Literal[False] = False


class SupervisedBoardAssessment(BaseModel):
    """Read-only assessment bound to one captured supervised run/session."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(min_length=1, max_length=100)
    browser_session_id: str = Field(min_length=1, max_length=100)
    assessment: BoardAdapterAssessment
    captured_at: datetime
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    read_only: Literal[True] = True
