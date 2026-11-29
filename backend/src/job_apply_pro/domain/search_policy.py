"""Revisioned configuration and conservative evidence; never execution authority."""

from enum import StrEnum
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from job_apply_pro.domain.browser import BrowserEngine
from job_apply_pro.domain.portals import PortalKind


class StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def exact_origin(url: str) -> str:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or "*" in parsed.hostname
        or any(c.isspace() for c in url)
        or parsed.username
        or parsed.password
        or parsed.fragment
        or parsed.port not in (None, 443)
    ):
        raise ValueError("An exact HTTPS origin without credentials is required")
    return f"https://{parsed.hostname.lower()}"


class ProviderAccountBinding(StrictModel):
    id: UUID
    profile_id: UUID
    portal: PortalKind
    browser_engine: BrowserEngine
    browser_profile_name: str = Field(pattern=r"^[A-Za-z0-9_-]+$", max_length=80)
    allowed_origins: tuple[str, ...] = Field(min_length=1, max_length=20)
    enabled: bool = False

    @model_validator(mode="after")
    def origins(self) -> "ProviderAccountBinding":
        from job_apply_pro.domain.provider_setup import validate_provider_profile

        validate_provider_profile(
            self.browser_profile_name, self.profile_id, self.portal.value, self.allowed_origins
        )
        if (
            self.browser_profile_name.casefold().startswith("provider-")
            and self.browser_engine != BrowserEngine.CHROMIUM
        ):
            raise ValueError("Managed provider profiles use their original Chromium engine")
        if len(set(self.allowed_origins)) != len(self.allowed_origins):
            raise ValueError("Origins must be unique")
        if any(exact_origin(value) != value for value in self.allowed_origins):
            raise ValueError("Use exact origins, without paths or wildcards")
        return self


class SearchFilters(StrictModel):
    titles: tuple[str, ...] = ()
    employers: tuple[str, ...] = ()
    locations: tuple[str, ...] = ()
    required_keywords: tuple[str, ...] = ()
    excluded_keywords: tuple[str, ...] = ()
    remote: bool | None = None
    minimum_compensation: int | None = Field(default=None, ge=0)
    maximum_posting_age_days: int | None = Field(default=None, ge=0)
    maximum_travel_percent: int | None = Field(default=None, ge=0, le=100)
    clearance: str | None = None
    sponsorship: bool | None = None
    industry: str | None = None
    seniority: str | None = None

    @model_validator(mode="after")
    def bounded_terms(self) -> "SearchFilters":
        for name in ("titles", "employers", "locations", "required_keywords", "excluded_keywords"):
            values = getattr(self, name)
            if len(values) > 50 or any(not v.strip() or len(v) > 200 for v in values):
                raise ValueError("Filter terms must be nonblank and bounded")
        return self


class SearchPolicy(StrictModel):
    id: UUID
    profile_id: UUID
    account_binding_id: UUID
    account_binding_revision: int = Field(ge=1)
    portal: PortalKind
    enabled: bool = False
    saved_search_url: str | None = Field(default=None, max_length=2000)
    greenhouse_board_token: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    max_pages: int = Field(default=1, ge=1, le=10)
    max_results: int = Field(default=20, ge=1, le=100)
    filters: SearchFilters = Field(default_factory=SearchFilters)

    @model_validator(mode="after")
    def source(self) -> "SearchPolicy":
        if (self.saved_search_url is None) == (self.greenhouse_board_token is None):
            raise ValueError("Choose exactly one saved search URL or Greenhouse board token")
        if self.saved_search_url is not None:
            exact_origin(self.saved_search_url)
        if self.greenhouse_board_token is not None and self.portal != PortalKind.GREENHOUSE:
            raise ValueError("Board tokens are only supported for Greenhouse")
        return self


class SearchPolicyReference(StrictModel):
    policy_id: UUID
    revision: int = Field(ge=1)


class StoredAccountBinding(StrictModel):
    binding: ProviderAccountBinding
    revision: int = Field(ge=1)


class StoredSearchPolicy(StrictModel):
    policy: SearchPolicy
    revision: int = Field(ge=1)


class AccountBindingUpdate(StrictModel):
    binding: ProviderAccountBinding
    expected_revision: int = Field(ge=0)


class SearchPolicyUpdate(StrictModel):
    policy: SearchPolicy
    expected_revision: int = Field(ge=0)


class SearchConfiguration(StrictModel):
    bindings: list[StoredAccountBinding]
    policies: list[StoredSearchPolicy]
    execution_available: Literal[False] = False


class SearchListingEvidence(StrictModel):
    """Only populate fields directly observed by a qualified evidence adapter."""

    portal: PortalKind
    canonical_url: str
    page_fingerprint: str = Field(min_length=1, max_length=200)
    title: str | None = None
    employer: str | None = None
    location: str | None = None
    remote: bool | None = None
    description: str | None = None


class FilterOutcome(StrEnum):
    MATCH = "MATCH"
    NO_MATCH = "NO_MATCH"
    UNKNOWN = "UNKNOWN"


class SearchFilterAssessment(StrictModel):
    outcome: FilterOutcome
    fields: dict[str, FilterOutcome]
    eligible: bool


class CapturedSearchReviewCommand(StrictModel):
    reference: SearchPolicyReference
    run_id: UUID
    browser_session_id: UUID
    page_fingerprint: str = Field(min_length=1, max_length=200)
