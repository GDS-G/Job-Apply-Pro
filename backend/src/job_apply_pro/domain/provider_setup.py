"""Manual provider sign-in scope. No application or account-identity authority."""

import hashlib
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


PROVIDER_HOME = {
    "linkedin": "https://www.linkedin.com/",
    "indeed": "https://www.indeed.com/",
    "dice": "https://www.dice.com/",
    "careerbuilder": "https://www.careerbuilder.com/",
    "monster": "https://www.monster.com/",
    "glassdoor": "https://www.glassdoor.com/",
    "ziprecruiter": "https://www.ziprecruiter.com/",
}
Provider = Literal[
    "linkedin", "indeed", "dice", "careerbuilder", "monster", "glassdoor", "ziprecruiter"
]


def is_provider_setup(workflow_id: str) -> bool:
    return workflow_id.startswith("provider-setup:")


class ProviderSetupCommand(StrictModel):
    provider: Provider


class ProviderSetupScope(ProviderSetupCommand):
    profile_id: UUID
    browser_session_id: UUID

    @property
    def workflow_id(self) -> str:
        return f"provider-setup:{self.profile_id}:{self.provider}"

    @property
    def profile_name(self) -> str:
        digest = hashlib.sha256(self.workflow_id.encode()).hexdigest()[:32]
        return f"provider-{self.provider}-{digest}"

    @property
    def start_url(self) -> str:
        return PROVIDER_HOME[self.provider]

    @property
    def allowed_origins(self) -> list[str]:
        return [self.start_url.rstrip("/"), self.start_url.replace("www.", "").rstrip("/")]


class ProviderSetupAuthority(Protocol):
    def validate_provider_setup(self, scope: ProviderSetupScope) -> None: ...


class ProviderSetupReview(StrictModel):
    id: UUID
    scope: ProviderSetupScope
    profile_name: str
    start_url: str
    allowed_origins: list[str]
    expires_at: datetime
    review_fingerprint: str


class ProviderSetupApproval(StrictModel):
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["OPEN MANUAL PROVIDER SIGN IN"]


def validate_provider_profile(
    profile_name: str,
    profile_id: UUID | str,
    provider: str,
    allowed_origins: list[str] | tuple[str, ...],
) -> None:
    """Reserved managed profiles cannot cross candidate, provider or origin boundaries."""
    if not profile_name.casefold().startswith("provider-"):
        return
    scope = ProviderSetupScope.model_validate(
        {"profile_id": profile_id, "provider": provider.lower(), "browser_session_id": UUID(int=0)}
    )
    if profile_name != scope.profile_name or set(allowed_origins) != set(scope.allowed_origins):
        raise ValueError(
            "Managed provider profile belongs to another candidate, provider or origin scope"
        )
