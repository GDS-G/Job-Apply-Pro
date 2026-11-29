"""Manual provider sign-in admission, separate from application and search execution."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from job_apply_pro.api.routes.browser import BrowserServiceDependency
from job_apply_pro.domain.browser import BrowserSessionSnapshot
from job_apply_pro.domain.provider_setup import (
    ProviderSetupApproval,
    ProviderSetupCommand,
    ProviderSetupReview,
)
from job_apply_pro.services.provider_setup import ProviderSetupService
from job_apply_pro.storage.database import SessionFactory
from job_apply_pro.storage.provider_setup_repository import ProviderSetupRepository

router = APIRouter(prefix="/provider-setup/profiles", tags=["manual-provider-setup"])


def get_service(browser: BrowserServiceDependency) -> ProviderSetupService:
    return ProviderSetupService(ProviderSetupRepository(SessionFactory), browser)


Service = Annotated[ProviderSetupService, Depends(get_service)]


def failure(error: Exception) -> HTTPException:
    return HTTPException(
        409, "Provider setup is unavailable or needs review. No automatic retry was made."
    )


@router.post("/{profile_id}/preview", response_model=ProviderSetupReview)
def preview(
    profile_id: UUID, command: ProviderSetupCommand, service: Service
) -> ProviderSetupReview:
    try:
        return service.preview(profile_id, command)
    except (ValueError, LookupError, RuntimeError) as error:
        raise failure(error) from error


@router.post("/{profile_id}/reviews/{review_id}/open", response_model=BrowserSessionSnapshot)
def open_setup(
    profile_id: UUID, review_id: UUID, approval: ProviderSetupApproval, service: Service
) -> BrowserSessionSnapshot:
    try:
        return service.open(profile_id, review_id, approval)
    except (ValueError, LookupError, RuntimeError) as error:
        raise failure(error) from error


@router.post("/{profile_id}/sessions", response_model=list[BrowserSessionSnapshot])
def sessions(
    profile_id: UUID, command: ProviderSetupCommand, service: Service
) -> list[BrowserSessionSnapshot]:
    try:
        return service.sessions(profile_id, command)
    except (ValueError, LookupError, RuntimeError) as error:
        raise failure(error) from error


@router.post("/{profile_id}/sessions/{session_id}/close", response_model=BrowserSessionSnapshot)
def close(profile_id: UUID, session_id: UUID, service: Service) -> BrowserSessionSnapshot:
    try:
        return service.close(profile_id, session_id)
    except (ValueError, LookupError, RuntimeError) as error:
        raise failure(error) from error
