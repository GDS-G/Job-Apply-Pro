"""Managed sign-in profiles stay bound to their candidate, provider and engine."""

from uuid import UUID

import pytest
from pydantic import ValidationError

from job_apply_pro.domain.provider_setup import ProviderSetupScope
from job_apply_pro.domain.search_policy import ProviderAccountBinding
from test_search_policy import PROFILE, binding


def managed_binding() -> dict[str, object]:
    scope = ProviderSetupScope(
        profile_id=PROFILE, provider="linkedin", browser_session_id=UUID(int=4)
    )
    return {
        **binding().model_dump(),
        "browser_profile_name": scope.profile_name,
        "allowed_origins": tuple(scope.allowed_origins),
    }


def test_matching_provider_profile_can_be_bound_to_search() -> None:
    assert ProviderAccountBinding.model_validate(managed_binding()).profile_id == PROFILE


@pytest.mark.parametrize(
    "change",
    [
        {"profile_id": UUID(int=8)},
        {"portal": "INDEED"},
        {"browser_engine": "chrome"},
        {"allowed_origins": ("https://www.linkedin.com",)},
        {
            "allowed_origins": (
                "https://www.linkedin.com",
                "https://linkedin.com",
                "https://other.example",
            )
        },
        {"browser_profile_name": "provider-linkedin-forged"},
    ],
)
def test_managed_profile_cannot_be_rebound(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ProviderAccountBinding.model_validate({**managed_binding(), **change})


def test_existing_unreserved_profiles_remain_compatible() -> None:
    assert ProviderAccountBinding.model_validate(binding().model_dump()) == binding()
