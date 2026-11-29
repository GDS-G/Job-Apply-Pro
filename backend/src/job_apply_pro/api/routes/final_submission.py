"""Separate native final review, one-use submission and read-only reconciliation."""

from typing import Annotated

from fastapi import APIRouter, Depends

from job_apply_pro.api.routes.application_authority import Service as AuthorityService
from job_apply_pro.api.routes.application_authority import _checked
from job_apply_pro.config import get_settings
from job_apply_pro.domain.final_submission import (
    FinalSubmissionApproval,
    FinalSubmissionPreview,
    FinalSubmissionRequest,
    FinalSubmissionResult,
)
from job_apply_pro.services.final_submission import FinalSubmissionService
from job_apply_pro.storage.final_submission_repository import FinalSubmissionRepository

router = APIRouter(
    prefix="/applications/{application_id}/final-submission", tags=["final-submission"]
)


def get_final_service(authority: AuthorityService) -> FinalSubmissionService:
    return FinalSubmissionService(
        authority,
        FinalSubmissionRepository(authority.sessions, authority.cipher),
        enabled=get_settings().supervised_portal_submission_enabled,
    )


Service = Annotated[FinalSubmissionService, Depends(get_final_service)]


@router.get("", response_model=list[FinalSubmissionResult])
def list_receipts(application_id: str, service: Service) -> list[FinalSubmissionResult]:
    return _checked(
        lambda: [service.result(r) for r in service.repository.list_for_application(application_id)]
    )


@router.post("/preview", response_model=FinalSubmissionPreview)
def preview(
    application_id: str, request: FinalSubmissionRequest, service: Service
) -> FinalSubmissionPreview:
    return _checked(lambda: service.preview(application_id, request))


@router.post("/submit", response_model=FinalSubmissionResult)
def submit(
    application_id: str, request: FinalSubmissionApproval, service: Service
) -> FinalSubmissionResult:
    return _checked(lambda: service.submit(application_id, request))


@router.post("/{receipt_id}/reconcile", response_model=FinalSubmissionResult)
def reconcile(application_id: str, receipt_id: str, service: Service) -> FinalSubmissionResult:
    return _checked(lambda: service.reconcile(application_id, receipt_id))
