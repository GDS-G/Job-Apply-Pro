"""Native-reviewed saved board launch contracts. Renderer cannot select authority."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from job_apply_pro.domain.board_adapters import BoardJobIdentity
from job_apply_pro.domain.browser import BrowserAuthorityContext, BrowserEngine
from job_apply_pro.domain.employer_handoff import EmployerSourceContext


class BoardApplicationPreview(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    policy_version: Literal["saved-board-launch/1"] = "saved-board-launch/1"
    phase: Literal["OPEN", "START", "READY"]
    context: EmployerSourceContext
    job: BoardJobIdentity
    title: str
    employer: str
    run_id: str
    browser_session_id: str
    profile_name: str
    engine: BrowserEngine
    origin: str
    page_fingerprint: str
    browser_authority: BrowserAuthorityContext
    control_key: str | None = None
    control_label: str | None = None
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")


class BoardApplicationApproval(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["OPEN REVIEWED SAVED BOARD APPLICATION"]
