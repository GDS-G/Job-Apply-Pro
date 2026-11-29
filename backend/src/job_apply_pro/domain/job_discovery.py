"""Public discovery is not an application or an eligibility determination."""

import hashlib
import json
import re
from datetime import datetime
from typing import Final, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from job_apply_pro.domain.applications import Application
from job_apply_pro.domain.board_discovery import BOARD_REVIEWED_SOURCES, BoardSavedJobReview
from job_apply_pro.domain.jobs import Job
from job_apply_pro.domain.workbench import WorkflowRunSnapshot

SOURCE = "greenhouse-public"
LINKEDIN_SOURCE: Final = "linkedin-reviewed"
REVIEWED_SOURCES = frozenset({SOURCE, LINKEDIN_SOURCE}) | BOARD_REVIEWED_SOURCES
_UUID_PATTERN = r"^[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}$"


class GreenhouseBoardRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    board_token: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,99}$")

    @field_validator("board_token")
    @classmethod
    def public_board_only(cls, value: str) -> str:
        if value.casefold() == "internal":
            raise ValueError("Only external public board tokens are supported")
        return value


class GreenhouseReviewRequest(GreenhouseBoardRequest):
    posting_id: str = Field(pattern=r"^[1-9][0-9]{0,18}$")

    @field_validator("posting_id")
    @classmethod
    def bounded_posting_id(cls, value: str) -> str:
        if int(value) > 9_223_372_036_854_775_807:
            raise ValueError("Posting identifier exceeds the supported range")
        return value


class GreenhouseImportRequest(GreenhouseReviewRequest):
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    profile_id: str = Field(min_length=1, max_length=100)


class GreenhouseJobSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    posting_id: str
    title: str = Field(min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    source_url: str | None
    navigation_supported: bool


class GreenhouseJobList(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    board_token: str
    board_name: str
    fetched_at: datetime
    jobs: list[GreenhouseJobSummary] = Field(max_length=1000)
    excluded_prospect_count: int = Field(ge=0)


class GreenhouseJobReview(GreenhouseJobSummary):
    board_token: str
    employer: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=50_000)
    api_url: str
    reported_url: str
    provider_updated_at: str | None
    fetched_at: datetime
    normalizer_version: str
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    qualification_status: Literal["NOT_EVALUATED"] = "NOT_EVALUATED"


class GreenhouseImportResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    outcome: Literal["IMPORTED", "EXISTING", "STALE_REVIEW", "SOURCE_CHANGED", "SOURCE_UNAVAILABLE"]
    job: Job | None = None
    workflow: WorkflowRunSnapshot | None = None
    notice: str


class LinkedInImportRequest(BaseModel):
    """Only identifiers and expected proofs cross the renderer boundary."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    profile_id: str = Field(min_length=1, max_length=100)
    workflow_id: str = Field(min_length=1, max_length=100)
    browser_session_id: str = Field(pattern=_UUID_PATTERN)
    page_fingerprint: str = Field(pattern=r"^[a-f0-9]{32}$")
    content_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")


class LinkedInSourceCapture(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(pattern=_UUID_PATTERN)
    workflow_id: str = Field(min_length=1, max_length=100)
    browser_session_id: str = Field(pattern=_UUID_PATTERN)
    page_fingerprint: str = Field(min_length=1, max_length=200)
    captured_at: datetime
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    identity_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")

    @field_validator("captured_at")
    @classmethod
    def aware_capture(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Capture requires an explicit UTC offset")
        return value


class LinkedInSavedJobReview(BaseModel):
    """Immutable content identity is independent of changing observation evidence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_kind: Literal["linkedin-reviewed"] = LINKEDIN_SOURCE
    policy_version: Literal["reviewed-linkedin-source/1"] = "reviewed-linkedin-source/1"
    normalizer_version: Literal["linkedin-job-posting-v1"] = "linkedin-job-posting-v1"
    external_id: str = Field(pattern=r"^[1-9][0-9]{0,18}$")
    title: str = Field(min_length=1, max_length=200)
    employer: str = Field(min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    description: str = Field(min_length=1, max_length=50_000)
    description_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_url: str = Field(min_length=1, max_length=2_000)
    content_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    capture: LinkedInSourceCapture
    qualification_status: Literal["NOT_EVALUATED"] = "NOT_EVALUATED"

    @model_validator(mode="after")
    def consistent_identity(self) -> "LinkedInSavedJobReview":
        parsed = urlsplit(self.source_url)
        try:
            port = parsed.port
        except ValueError:
            raise ValueError("Saved source requires a canonical LinkedIn URL") from None
        if (
            parsed.scheme != "https"
            or parsed.hostname not in {"linkedin.com", "www.linkedin.com"}
            or port not in {None, 443}
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or re.fullmatch(r"/jobs/view/" + self.external_id + r"/?", parsed.path) is None
            or int(self.external_id) > 9_223_372_036_854_775_807
        ):
            raise ValueError("Saved source requires a canonical LinkedIn URL and identifier")
        if hashlib.sha256(self.description.encode()).hexdigest() != self.description_hash:
            raise ValueError("Saved description hash is inconsistent")
        if linkedin_content_fingerprint(self.content_payload()) != self.content_fingerprint:
            raise ValueError("Saved source content fingerprint is inconsistent")
        return self

    def content_payload(self) -> dict[str, object]:
        return self.model_dump(mode="json", exclude={"capture", "content_fingerprint"})


def linkedin_content_fingerprint(payload: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode()
    ).hexdigest()


ReviewedJobSource = GreenhouseJobReview | LinkedInSavedJobReview | BoardSavedJobReview


class LinkedInImportResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    outcome: Literal["IMPORTED", "EXISTING", "STALE_REVIEW", "SOURCE_CHANGED"]
    job: Job | None = None
    application: Application | None = None
    workflow: WorkflowRunSnapshot | None = None
    notice: str
