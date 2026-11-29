"""Authenticated, explicit due-step invocation. No timer or auto-activation."""

from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from job_apply_pro.api.routes.job_readiness import get_full_application_execution_service
from job_apply_pro.api.routes.portals import get_supervised_portal_service
from job_apply_pro.api.scheduled_step_runtime import polling_control
from job_apply_pro.domain.scheduled_steps import (
    ScheduledStepCommand,
    ScheduledStepContext,
    ScheduledStepGrant,
    ScheduledStepGrantRequest,
    ScheduledStepPollingStatus,
    ScheduledStepPollingUpdate,
    ScheduledStepReport,
)
from job_apply_pro.services.full_application_execution import FullApplicationExecutionService
from job_apply_pro.services.scheduled_steps import ScheduledStepService
from job_apply_pro.services.supervised_portals import (
    SupervisedPortalPolicyError,
    SupervisedPortalService,
    SupervisedPortalStateError,
)
from job_apply_pro.storage.database import SessionFactory
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.scheduled_step_repository import ScheduledStepRepository

router = APIRouter(prefix="/scheduled-steps", tags=["scheduled-steps"])


def get_service(
    supervised: Annotated[SupervisedPortalService, Depends(get_supervised_portal_service)],
    executor: Annotated[
        FullApplicationExecutionService, Depends(get_full_application_execution_service)
    ],
) -> ScheduledStepService:
    return ScheduledStepService(ScheduledStepRepository(SessionFactory), supervised, executor)


Service = Annotated[ScheduledStepService, Depends(get_service)]


def call[T](action: Callable[[], T]) -> T:
    try:
        return action()
    except LookupError:
        raise HTTPException(404, "Scheduled step or application was not found") from None
    except (RecurringWorkflowConflictError, SupervisedPortalStateError):
        raise HTTPException(
            409, "Scheduled authority or current page changed; capture and review again"
        ) from None
    except (ValueError, SupervisedPortalPolicyError):
        raise HTTPException(422, "Scheduled step scope or policy is invalid") from None


@router.get("/applications/{application_id}/context", response_model=ScheduledStepContext)
def context(application_id: str, service: Service) -> ScheduledStepContext:
    return call(lambda: service.context(application_id))


@router.post("/profiles/{profile_id}/grants", response_model=ScheduledStepGrant)
def issue(
    profile_id: UUID, request: ScheduledStepGrantRequest, service: Service
) -> ScheduledStepGrant:
    return call(lambda: service.issue(profile_id, request))


@router.get("/profiles/{profile_id}/grants", response_model=list[ScheduledStepGrant])
def grants(profile_id: UUID, service: Service) -> list[ScheduledStepGrant]:
    return call(lambda: service.repository.list_grants(profile_id))


@router.post("/profiles/{profile_id}/revoke", response_model=ScheduledStepGrant)
def revoke(profile_id: UUID, command: ScheduledStepCommand, service: Service) -> ScheduledStepGrant:
    return call(
        lambda: service.repository.revoke(profile_id, command.grant_id, command.expected_revision)
    )


@router.post("/profiles/{profile_id}/run-due", response_model=ScheduledStepReport)
def run_due(
    profile_id: UUID, command: ScheduledStepCommand, service: Service
) -> ScheduledStepReport:
    return call(lambda: service.run_due(profile_id, command))


@router.get("/profiles/{profile_id}/reports", response_model=list[ScheduledStepReport])
def reports(profile_id: UUID, service: Service) -> list[ScheduledStepReport]:
    return call(lambda: service.repository.reports(profile_id))


@router.get("/polling", response_model=ScheduledStepPollingStatus)
def polling_status() -> ScheduledStepPollingStatus:
    return polling_control.status()


@router.post("/polling", response_model=ScheduledStepPollingStatus)
def configure_polling(command: ScheduledStepPollingUpdate) -> ScheduledStepPollingStatus:
    return call(lambda: polling_control.update(command))
