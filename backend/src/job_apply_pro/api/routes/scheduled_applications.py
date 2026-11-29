"""Native-reviewed schedule grants; no API endpoint starts or repeats a due run."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, sessionmaker

from job_apply_pro.api.routes.application_authority import Service as AuthorityService
from job_apply_pro.api.routes.application_authority import _checked
from job_apply_pro.api.routes.core import CipherDependency, SessionDependency
from job_apply_pro.api.scheduled_step_runtime import polling_available
from job_apply_pro.config import get_settings
from job_apply_pro.domain.scheduled_applications import (
    ScheduledApplicationApproval,
    ScheduledApplicationCommand,
    ScheduledApplicationGrant,
    ScheduledApplicationGrantView,
    ScheduledApplicationPreviewRequest,
    ScheduledApplicationReview,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.application_field_driver import ApplicationFieldDriver
from job_apply_pro.services.field_bindings import ApplicationFieldBindingService
from job_apply_pro.services.scheduled_applications import ScheduledApplicationService
from job_apply_pro.storage.field_binding_repository import ApplicationFieldBindingRepository
from job_apply_pro.storage.knowledge_repository import CandidateKnowledgeRepository
from job_apply_pro.storage.scheduled_application_repository import ScheduledApplicationRepository

router = APIRouter(
    prefix="/recurring/profiles/{profile_id}/applications/{application_id}/scheduled-authorities",
    tags=["scheduled-applications"],
)


def get_service(
    authority: AuthorityService, session: SessionDependency, cipher: CipherDependency
) -> ScheduledApplicationService:
    sessions: sessionmaker[Session] = sessionmaker(bind=session.get_bind(), expire_on_commit=False)
    knowledge = CandidateKnowledgeRepository(session)
    driver = ApplicationFieldDriver(
        authority,
        knowledge,
        ApplicationFieldBindingService(
            knowledge, ApplicationFieldBindingRepository(session), cipher
        ),
        enabled=get_settings().supervised_field_execution_enabled,
    )
    return ScheduledApplicationService(
        ScheduledApplicationRepository(sessions, cipher),
        authority,
        driver,
        enabled=polling_available,
    )


Service = Annotated[ScheduledApplicationService, Depends(get_service)]


@router.get("", response_model=list[ScheduledApplicationGrantView])
def list_grants(
    profile_id: UUID, application_id: str, service: Service
) -> list[ScheduledApplicationGrantView]:
    return _checked(
        lambda: [
            ScheduledApplicationGrantView.model_validate(
                g.model_dump()
                | {"current_runtime": g.preview.runtime_epoch == service.repository.runtime_epoch}
            )
            for g in service.repository.list_for_application(profile_id, application_id)
        ]
    )


@router.post("/preview", response_model=ScheduledApplicationReview)
def preview(
    profile_id: UUID,
    application_id: str,
    request: ScheduledApplicationPreviewRequest,
    service: Service,
) -> ScheduledApplicationReview:
    def action() -> ScheduledApplicationReview:
        result = service.preview(profile_id, application_id, request)
        return ScheduledApplicationReview(preview=result, review_fingerprint=result.fingerprint)

    return _checked(action)


@router.post("", response_model=ScheduledApplicationGrant)
def approve(
    profile_id: UUID, application_id: str, request: ScheduledApplicationApproval, service: Service
) -> ScheduledApplicationGrant:
    return _checked(lambda: service.approve(profile_id, application_id, request))


@router.post("/{grant_id}/revoke", response_model=ScheduledApplicationGrant)
def revoke(
    profile_id: UUID,
    application_id: str,
    grant_id: UUID,
    command: ScheduledApplicationCommand,
    service: Service,
) -> ScheduledApplicationGrant:
    return _checked(
        lambda: service.repository.revoke(
            profile_id, application_id, grant_id, command.expected_revision, utc_now()
        )
    )
