"""Local preparation endpoints deliberately have no browser dependency."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.exc import SQLAlchemyError

from job_apply_pro.api.routes.core import CipherDependency
from job_apply_pro.api.routes.search_execution import error_response
from job_apply_pro.domain.recurring_preparation import (
    RecurringPreparationCommand,
    RecurringPreparationView,
)
from job_apply_pro.services.search_execution import RUNTIME_EPOCH
from job_apply_pro.storage.database import SessionFactory
from job_apply_pro.storage.recurring_preparation_repository import RecurringPreparationRepository

router = APIRouter(prefix="/search/profiles", tags=["local-recurring-preparation"])


def get_preparation_repository(cipher: CipherDependency) -> RecurringPreparationRepository:
    return RecurringPreparationRepository(SessionFactory, cipher, RUNTIME_EPOCH)


Repository = Annotated[RecurringPreparationRepository, Depends(get_preparation_repository)]


@router.get("/{profile_id}/recurring-preparations", response_model=list[RecurringPreparationView])
def list_preparations(profile_id: UUID, repository: Repository) -> list[RecurringPreparationView]:
    try:
        return repository.list_preparations(profile_id)
    except (LookupError, RuntimeError, ValueError, SQLAlchemyError) as error:
        raise error_response(error) from error


@router.post("/{profile_id}/recurring-preparations", response_model=RecurringPreparationView)
def prepare(
    profile_id: UUID, command: RecurringPreparationCommand, repository: Repository
) -> RecurringPreparationView:
    try:
        return repository.prepare(profile_id, command)
    except (LookupError, RuntimeError, ValueError, SQLAlchemyError) as error:
        raise error_response(error) from error
