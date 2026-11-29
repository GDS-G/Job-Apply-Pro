"""Versioned, exact captured board content. No applicant answers or submission authority."""

import hashlib
import json
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from job_apply_pro.domain.applications import Application
from job_apply_pro.domain.jobs import Job
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.domain.workbench import WorkflowRunSnapshot

BOARD_SOURCE_BY_PORTAL = {
    PortalKind.INDEED: "indeed-reviewed",
    PortalKind.DICE: "dice-reviewed",
    PortalKind.CAREERBUILDER: "careerbuilder-reviewed",
    PortalKind.MONSTER: "monster-reviewed",
    PortalKind.GLASSDOOR: "glassdoor-reviewed",
    PortalKind.ZIPRECRUITER: "ziprecruiter-reviewed",
}
BOARD_REVIEWED_SOURCES = frozenset(BOARD_SOURCE_BY_PORTAL.values())
_UUID = r"^[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}$"


def board_source_fingerprint(payload: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()
    ).hexdigest()


class BoardSourceCapture(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(pattern=_UUID)
    workflow_id: str = Field(min_length=1, max_length=100)
    browser_session_id: str = Field(pattern=_UUID)
    page_fingerprint: str = Field(pattern=r"^[a-f0-9]{32}$")
    captured_at: datetime
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    assessment_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    capture_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")

    @field_validator("captured_at")
    @classmethod
    def aware_capture(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Capture requires an explicit UTC offset")
        return value

    @model_validator(mode="after")
    def capture_is_consistent(self) -> "BoardSourceCapture":
        payload = self.model_dump(mode="json", exclude={"capture_fingerprint"})
        if board_source_fingerprint(payload) != self.capture_fingerprint:
            raise ValueError("Saved capture fingerprint is inconsistent")
        return self


class BoardSavedJobReview(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_kind: Literal[
        "indeed-reviewed",
        "dice-reviewed",
        "careerbuilder-reviewed",
        "monster-reviewed",
        "glassdoor-reviewed",
        "ziprecruiter-reviewed",
    ]
    portal: PortalKind
    policy_version: Literal["reviewed-board-source/1"] = "reviewed-board-source/1"
    normalizer_version: Literal["board-observation-plan/1"] = "board-observation-plan/1"
    external_id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    employer: str = Field(min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    description: str = Field(min_length=1, max_length=50_000)
    description_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_url: str = Field(min_length=1, max_length=2_000)
    content_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    capture: BoardSourceCapture
    qualification_status: Literal["NOT_EVALUATED"] = "NOT_EVALUATED"

    @model_validator(mode="after")
    def source_is_consistent(self) -> "BoardSavedJobReview":
        # This provider adapter is pure and network-inert. Reuse its exact identity
        # contract rather than introducing a second, more permissive URL parser.
        from job_apply_pro.portals.board_adapters import BoardAdapter

        if BOARD_SOURCE_BY_PORTAL.get(self.portal) != self.source_kind:
            raise ValueError("Saved board source discriminator is inconsistent")
        identity = BoardAdapter(self.portal).identify_job(self.source_url)
        if identity.canonical_url != self.source_url or identity.external_id != self.external_id:
            raise ValueError("Saved board URL and identifier are inconsistent")
        if hashlib.sha256(self.description.encode()).hexdigest() != self.description_hash:
            raise ValueError("Saved description hash is inconsistent")
        if board_source_fingerprint(self.content_payload()) != self.content_fingerprint:
            raise ValueError("Saved source content fingerprint is inconsistent")
        return self

    def content_payload(self) -> dict[str, object]:
        return self.model_dump(mode="json", exclude={"capture", "content_fingerprint"})


class BoardImportRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    profile_id: str = Field(min_length=1, max_length=100)
    workflow_id: str = Field(min_length=1, max_length=100)
    browser_session_id: str = Field(pattern=_UUID)
    page_fingerprint: str = Field(pattern=r"^[a-f0-9]{32}$")
    content_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")


class BoardImportResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    outcome: Literal["IMPORTED", "EXISTING", "STALE_REVIEW", "SOURCE_CHANGED"]
    job: Job | None = None
    application: Application | None = None
    workflow: WorkflowRunSnapshot | None = None
    notice: str
