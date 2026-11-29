"""Authenticated native standing-search review and read-only occurrence history."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from job_apply_pro.api.recurring_search_runtime import recurring_search_available
from job_apply_pro.api.routes.browser import BrowserServiceDependency, CipherDependency
from job_apply_pro.api.routes.search_execution import error_response
from job_apply_pro.domain.recurring_search import (
    RecurringSearchApproval,
    RecurringSearchCommand,
    RecurringSearchControl,
    RecurringSearchGrant,
    RecurringSearchOccurrence,
)
from job_apply_pro.services.recurring_search import RecurringSearchService
from job_apply_pro.services.search_execution import RUNTIME_EPOCH
from job_apply_pro.storage.database import SessionFactory
from job_apply_pro.storage.recurring_search_repository import RecurringSearchRepository

router = APIRouter(prefix="/search/profiles", tags=["recurring-read-only-search"])


def get_recurring_search_repository(cipher: CipherDependency) -> RecurringSearchRepository:
    return RecurringSearchRepository(SessionFactory, cipher, RUNTIME_EPOCH)


Repository = Annotated[RecurringSearchRepository, Depends(get_recurring_search_repository)]


def get_recurring_search_service(
    repository: Repository, browser: BrowserServiceDependency
) -> RecurringSearchService:
    return RecurringSearchService(repository, browser, enabled=recurring_search_available)


Service = Annotated[RecurringSearchService, Depends(get_recurring_search_service)]


@router.get("/{profile_id}/recurring", response_model=list[RecurringSearchGrant])
def list_grants(profile_id: UUID, repository: Repository) -> list[RecurringSearchGrant]:
    try:
        return repository.list_grants(profile_id)
    except (LookupError, RuntimeError, ValueError) as error:
        raise error_response(error) from error


@router.post("/{profile_id}/recurring/preview", response_model=RecurringSearchGrant)
def preview(
    profile_id: UUID, command: RecurringSearchCommand, service: Service
) -> RecurringSearchGrant:
    try:
        return service.preview(profile_id, command)
    except (LookupError, RuntimeError, ValueError) as error:
        raise error_response(error) from error


@router.post("/{profile_id}/recurring/{grant_id}/approve", response_model=RecurringSearchGrant)
def approve(
    profile_id: UUID, grant_id: UUID, approval: RecurringSearchApproval, service: Service
) -> RecurringSearchGrant:
    try:
        return service.approve(profile_id, grant_id, approval)
    except (LookupError, RuntimeError, ValueError) as error:
        raise error_response(error) from error


@router.post("/{profile_id}/recurring/{grant_id}/control", response_model=RecurringSearchGrant)
def control(
    profile_id: UUID, grant_id: UUID, command: RecurringSearchControl, service: Service
) -> RecurringSearchGrant:
    try:
        return service.control(profile_id, grant_id, command)
    except (LookupError, RuntimeError, ValueError) as error:
        raise error_response(error) from error


@router.get(
    "/{profile_id}/recurring/{grant_id}/occurrences", response_model=list[RecurringSearchOccurrence]
)
def occurrences(
    profile_id: UUID, grant_id: UUID, repository: Repository
) -> list[RecurringSearchOccurrence]:
    try:
        repository.get_grant(profile_id, grant_id)
        return repository.occurrences(profile_id, grant_id)
    except (LookupError, RuntimeError, ValueError) as error:
        raise error_response(error) from error
