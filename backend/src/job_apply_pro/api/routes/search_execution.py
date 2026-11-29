"""Authenticated explicit native-review search endpoints, never scheduler admission."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from job_apply_pro.api.routes.browser import BrowserServiceDependency, CipherDependency
from job_apply_pro.domain.search_execution import (
    SearchAccountApproval,
    SearchExecutionView,
    SearchOpenApproval,
    SearchOpenCommand,
)
from job_apply_pro.services.search_execution import (
    RUNTIME_EPOCH,
    SearchExecutionService,
    execution_view,
)
from job_apply_pro.storage.database import SessionFactory
from job_apply_pro.storage.search_execution_repository import SearchExecutionRepository

router = APIRouter(prefix="/search/profiles", tags=["reviewed-search-execution"])


def get_execution_repository(cipher: CipherDependency) -> SearchExecutionRepository:
    return SearchExecutionRepository(SessionFactory, cipher, RUNTIME_EPOCH)


Repository = Annotated[SearchExecutionRepository, Depends(get_execution_repository)]


def get_execution_service(
    repository: Repository, browser: BrowserServiceDependency
) -> SearchExecutionService:
    return SearchExecutionService(repository, browser)


Service = Annotated[SearchExecutionService, Depends(get_execution_service)]


def error_response(error: Exception) -> HTTPException:
    return HTTPException(
        404 if isinstance(error, LookupError) else 409,
        "Saved search review or browser context is unavailable; review current state",
    )


@router.get("/{profile_id}/executions", response_model=list[SearchExecutionView])
def list_executions(profile_id: UUID, repository: Repository) -> list[SearchExecutionView]:
    try:
        # Listing historical provenance must not instantiate or refresh a browser.
        return [
            execution_view(value, repository.runtime_epoch)
            for value in repository.list_executions(profile_id)
        ]
    except (LookupError, RuntimeError, ValueError) as error:
        raise error_response(error) from error


@router.post("/{profile_id}/executions/preview", response_model=SearchExecutionView)
def preview(profile_id: UUID, command: SearchOpenCommand, service: Service) -> SearchExecutionView:
    try:
        return service.preview_open(profile_id, command)
    except (LookupError, RuntimeError, ValueError) as error:
        raise error_response(error) from error


@router.post("/{profile_id}/executions/{execution_id}/open", response_model=SearchExecutionView)
def open_search(
    profile_id: UUID, execution_id: UUID, approval: SearchOpenApproval, service: Service
) -> SearchExecutionView:
    try:
        return service.open(profile_id, execution_id, approval)
    except (LookupError, RuntimeError, ValueError) as error:
        raise error_response(error) from error


@router.post(
    "/{profile_id}/executions/{execution_id}/account-preview", response_model=SearchExecutionView
)
def preview_account(profile_id: UUID, execution_id: UUID, service: Service) -> SearchExecutionView:
    try:
        return service.preview_account(profile_id, execution_id)
    except (LookupError, RuntimeError, ValueError) as error:
        raise error_response(error) from error


@router.post("/{profile_id}/executions/{execution_id}/capture", response_model=SearchExecutionView)
def capture(
    profile_id: UUID, execution_id: UUID, approval: SearchAccountApproval, service: Service
) -> SearchExecutionView:
    try:
        return service.capture(profile_id, execution_id, approval)
    except (LookupError, RuntimeError, ValueError) as error:
        raise error_response(error) from error


@router.post("/{profile_id}/executions/{execution_id}/close", response_model=SearchExecutionView)
def close_search(profile_id: UUID, execution_id: UUID, service: Service) -> SearchExecutionView:
    try:
        return service.close(profile_id, execution_id)
    except (LookupError, RuntimeError, ValueError) as error:
        raise error_response(error) from error
