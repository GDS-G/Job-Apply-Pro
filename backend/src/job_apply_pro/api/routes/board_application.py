"""Authenticated source-derived native reviewed board launch endpoints."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, sessionmaker

from job_apply_pro.api.routes.browser import BrowserServiceDependency
from job_apply_pro.api.routes.core import CipherDependency, SessionDependency
from job_apply_pro.api.routes.employer_handoff import Service as EmployerService
from job_apply_pro.api.routes.job_readiness import ReadinessService
from job_apply_pro.api.routes.portals import SupervisedPortalServiceDependency
from job_apply_pro.domain.board_application import BoardApplicationApproval, BoardApplicationPreview
from job_apply_pro.domain.portals import SupervisedPortalRunSnapshot
from job_apply_pro.services.board_application import BoardApplicationService
from job_apply_pro.services.external_effects import ExternalEffectService
from job_apply_pro.storage.external_effect_repository import ExternalEffectRepository

router = APIRouter(
    prefix="/applications/{application_id}/board-launch", tags=["saved-board-launch"]
)


def get_board_application_service(
    session: SessionDependency,
    cipher: CipherDependency,
    readiness: ReadinessService,
    browser: BrowserServiceDependency,
    supervised: SupervisedPortalServiceDependency,
    employer: EmployerService,
) -> BoardApplicationService:
    sessions: sessionmaker[Session] = sessionmaker(bind=session.get_bind(), expire_on_commit=False)
    return BoardApplicationService(
        readiness,
        employer,
        browser,
        supervised,
        ExternalEffectService(ExternalEffectRepository(sessions), cipher),
    )


Service = Annotated[BoardApplicationService, Depends(get_board_application_service)]


def checked[T](action: Callable[[], T]) -> T:
    try:
        return action()
    except (ValueError, LookupError, RuntimeError):
        raise HTTPException(
            status_code=409,
            detail=(
                "Saved-board launch needs fresh source, readiness and account review; "
                "inspect existing runs before retrying"
            ),
        ) from None


@router.get("", response_model=BoardApplicationPreview)
def preview(application_id: str, service: Service) -> BoardApplicationPreview:
    return checked(lambda: service.preview(application_id))


@router.post("", response_model=SupervisedPortalRunSnapshot)
def execute(
    application_id: str, approval: BoardApplicationApproval, service: Service
) -> SupervisedPortalRunSnapshot:
    return checked(lambda: service.execute(application_id, approval))
