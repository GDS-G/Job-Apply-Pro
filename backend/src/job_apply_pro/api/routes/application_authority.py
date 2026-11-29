"""Exact application grants. Native approval precedes issuing this local authority."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, sessionmaker

from job_apply_pro.api.routes.browser import BrowserServiceDependency
from job_apply_pro.api.routes.core import CipherDependency, SessionDependency
from job_apply_pro.api.routes.employer_handoff import Service as EmployerService
from job_apply_pro.api.routes.job_readiness import ReadinessService
from job_apply_pro.api.routes.portals import SupervisedPortalServiceDependency
from job_apply_pro.config import get_settings
from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorityApproval,
    ApplicationAuthorityContext,
    ApplicationAuthorityPreviewRequest,
    ApplicationAuthorityRevisionRequest,
    ApplicationAuthorization,
    ApplicationStepReceipt,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.application_authority import ApplicationAuthorityService
from job_apply_pro.services.application_coordinator import (
    ApplicationCoordinator,
    ApplicationRunReport,
)
from job_apply_pro.services.application_field_driver import ApplicationFieldDriver
from job_apply_pro.services.field_bindings import ApplicationFieldBindingService
from job_apply_pro.storage.application_authorization_repository import (
    ApplicationAuthorizationRepository,
)
from job_apply_pro.storage.field_binding_repository import ApplicationFieldBindingRepository
from job_apply_pro.storage.knowledge_repository import CandidateKnowledgeRepository

router = APIRouter(
    prefix="/applications/{application_id}/authority", tags=["application-authority"]
)


def get_authority_service(
    session: SessionDependency,
    cipher: CipherDependency,
    readiness: ReadinessService,
    browser: BrowserServiceDependency,
    supervised: SupervisedPortalServiceDependency,
    employer: EmployerService,
) -> ApplicationAuthorityService:
    sessions: sessionmaker[Session] = sessionmaker(bind=session.get_bind(), expire_on_commit=False)
    return ApplicationAuthorityService(
        sessions,
        cipher,
        ApplicationAuthorizationRepository(sessions, cipher),
        readiness,
        browser,
        supervised,
        employer,
    )


Service = Annotated[ApplicationAuthorityService, Depends(get_authority_service)]


def _checked[T](action: Callable[[], T]) -> T:
    try:
        return action()
    except (LookupError, ValueError, RuntimeError):
        raise HTTPException(
            status_code=409, detail="Application authority needs a fresh review or user attention"
        ) from None


def _owned(
    service: ApplicationAuthorityService, application_id: str, grant_id: str
) -> ApplicationAuthorization:
    grant = service.repository.get(grant_id)
    if grant.context.application_id != application_id:
        raise ValueError("Authority belongs to another application")
    return grant


@router.get("", response_model=list[ApplicationAuthorization])
def list_authorities(application_id: str, service: Service) -> list[ApplicationAuthorization]:
    return _checked(lambda: service.repository.list_for_application(application_id))


@router.post("/preview", response_model=ApplicationAuthorityContext)
def preview(
    application_id: str, request: ApplicationAuthorityPreviewRequest, service: Service
) -> ApplicationAuthorityContext:
    return _checked(lambda: service.preview(application_id, request))


@router.post("", response_model=ApplicationAuthorization)
def approve(
    application_id: str, request: ApplicationAuthorityApproval, service: Service
) -> ApplicationAuthorization:
    return _checked(lambda: service.approve(application_id, request))


@router.get("/{grant_id}/steps", response_model=list[ApplicationStepReceipt])
def steps(application_id: str, grant_id: str, service: Service) -> list[ApplicationStepReceipt]:
    def action() -> list[ApplicationStepReceipt]:
        _owned(service, application_id, grant_id)
        return service.repository.list_steps(grant_id)

    return _checked(action)


@router.post("/{grant_id}/revoke", response_model=ApplicationAuthorization)
def revoke(
    application_id: str,
    grant_id: str,
    request: ApplicationAuthorityRevisionRequest,
    service: Service,
) -> ApplicationAuthorization:
    def action() -> ApplicationAuthorization:
        _owned(service, application_id, grant_id)
        return service.repository.retire(grant_id, request.expected_revision, "REVOKED", utc_now())

    return _checked(action)


@router.post("/{grant_id}/run", response_model=ApplicationRunReport)
def run(
    application_id: str,
    grant_id: str,
    request: ApplicationAuthorityRevisionRequest,
    service: Service,
    session: SessionDependency,
    cipher: CipherDependency,
) -> ApplicationRunReport:
    def action() -> ApplicationRunReport:
        _owned(service, application_id, grant_id)
        knowledge = CandidateKnowledgeRepository(session)
        driver = ApplicationFieldDriver(
            service,
            knowledge,
            ApplicationFieldBindingService(
                knowledge, ApplicationFieldBindingRepository(session), cipher
            ),
            enabled=get_settings().supervised_field_execution_enabled,
        )
        return ApplicationCoordinator(service.repository, driver).run(
            grant_id, request.expected_revision
        )

    return _checked(action)
