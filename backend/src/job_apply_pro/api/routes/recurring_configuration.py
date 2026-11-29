"""Protected by the application's local API authentication middleware."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from job_apply_pro.domain.recurring_configuration import (
    BudgetUpdate,
    RecurringConfiguration,
    ScheduleConfiguration,
    ScheduleUpdate,
)
from job_apply_pro.domain.recurring_workflows import ProfileDispatchBudget
from job_apply_pro.services.recurring_configuration import RecurringConfigurationService
from job_apply_pro.storage.database import SessionFactory
from job_apply_pro.storage.recurring_workflow_repository import (
    RecurringWorkflowConflictError,
    RecurringWorkflowRepository,
)

router = APIRouter(prefix="/recurring/profiles", tags=["recurring-configuration"])


def get_service() -> RecurringConfigurationService:
    return RecurringConfigurationService(RecurringWorkflowRepository(SessionFactory))


Service = Annotated[RecurringConfigurationService, Depends(get_service)]


def translate(error: Exception) -> HTTPException:
    if isinstance(error, LookupError):
        return HTTPException(404, "Candidate profile was not found")
    if isinstance(error, RecurringWorkflowConflictError):
        return HTTPException(409, "Configuration changed; reload before saving")
    return HTTPException(422, "Invalid configuration or candidate scope")


@router.get("/{profile_id}", response_model=RecurringConfiguration)
def get_configuration(profile_id: UUID, service: Service) -> RecurringConfiguration:
    try:
        return service.get(profile_id)
    except (LookupError, RecurringWorkflowConflictError, ValueError) as error:
        raise translate(error) from error


@router.post("/{profile_id}/schedule", response_model=ScheduleConfiguration)
def save_schedule(
    profile_id: UUID, command: ScheduleUpdate, service: Service
) -> ScheduleConfiguration:
    try:
        return service.save_schedule(profile_id, command)
    except (LookupError, RecurringWorkflowConflictError, ValueError) as error:
        raise translate(error) from error


@router.post("/{profile_id}/budget", response_model=ProfileDispatchBudget)
def save_budget(profile_id: UUID, command: BudgetUpdate, service: Service) -> ProfileDispatchBudget:
    try:
        return service.save_budget(profile_id, command)
    except (LookupError, RecurringWorkflowConflictError, ValueError) as error:
        raise translate(error) from error
