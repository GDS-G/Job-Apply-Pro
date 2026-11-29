from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from job_apply_pro.api.routes.browser import BrowserServiceDependency
from job_apply_pro.api.routes.core import CipherDependency
from job_apply_pro.api.routes.job_readiness import ReadinessService, SessionDependency
from job_apply_pro.api.routes.portals import get_supervised_portal_service
from job_apply_pro.domain.employer_handoff import (
    EmployerBindingApproval,
    EmployerBindingRevocation,
    EmployerDestinationBinding,
    EmployerHandoffAdmission,
    EmployerHandoffApproval,
    EmployerHandoffPreviewRequest,
    EmployerHandoffState,
    EmployerIdentityReviewRequest,
)
from job_apply_pro.domain.portals import SupervisedPortalRunSnapshot
from job_apply_pro.services.employer_handoff import EmployerHandoffService, EmployerReviewError
from job_apply_pro.services.supervised_portals import SupervisedPortalService
from job_apply_pro.storage.employer_handoff_repository import (
    EmployerHandoffConflictError,
    EmployerHandoffRepository,
)
from job_apply_pro.storage.knowledge_repository import CandidateKnowledgeRepository

router = APIRouter(
    prefix="/applications/{application_id}/employer-handoff", tags=["employer-handoff"]
)


def get_employer_handoff_service(
    session: SessionDependency,
    cipher: CipherDependency,
    readiness: ReadinessService,
    browser: BrowserServiceDependency,
    supervised: Annotated[SupervisedPortalService, Depends(get_supervised_portal_service)],
) -> EmployerHandoffService:
    return EmployerHandoffService(
        EmployerHandoffRepository(session, cipher),
        readiness,
        CandidateKnowledgeRepository(session),
        browser,
        supervised,
        cipher,
    )


Service = Annotated[EmployerHandoffService, Depends(get_employer_handoff_service)]


def _review[ResultT](action: Callable[[], ResultT]) -> ResultT:
    try:
        return action()
    except (EmployerReviewError, EmployerHandoffConflictError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except (RuntimeError, ValueError, LookupError):
        raise HTTPException(
            status_code=409, detail="Employer review needs a fresh capture or user attention"
        ) from None


@router.get("", response_model=EmployerHandoffState)
def state(application_id: str, service: Service) -> EmployerHandoffState:
    return _review(lambda: service.state(application_id))


@router.post("/preview", response_model=EmployerHandoffAdmission)
def preview(
    application_id: str, request: EmployerHandoffPreviewRequest, service: Service
) -> EmployerHandoffAdmission:
    return _review(lambda: service.preview(application_id, request))


@router.post("/{admission_id}/launch", response_model=SupervisedPortalRunSnapshot)
def launch(
    application_id: str, admission_id: str, approval: EmployerHandoffApproval, service: Service
) -> SupervisedPortalRunSnapshot:
    return _review(lambda: service.launch(application_id, admission_id, approval))


@router.post("/{admission_id}/binding-preview", response_model=EmployerDestinationBinding)
def binding_preview(
    application_id: str, admission_id: str, request: EmployerIdentityReviewRequest, service: Service
) -> EmployerDestinationBinding:
    return _review(lambda: service.preview_binding(application_id, admission_id, request))


@router.post("/bindings/{binding_id}/approve", response_model=EmployerDestinationBinding)
def approve(
    application_id: str, binding_id: str, approval: EmployerBindingApproval, service: Service
) -> EmployerDestinationBinding:
    return _review(lambda: service.approve_binding(application_id, binding_id, approval))


@router.post("/bindings/{binding_id}/revoke", response_model=EmployerDestinationBinding)
def revoke(
    application_id: str, binding_id: str, approval: EmployerBindingRevocation, service: Service
) -> EmployerDestinationBinding:
    return _review(lambda: service.revoke_binding(application_id, binding_id, approval))
