"""Candidate-scoped search configuration. Saving never enables execution."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from job_apply_pro.api.routes.browser import BrowserServiceDependency
from job_apply_pro.api.routes.recurring_configuration import translate
from job_apply_pro.domain.search_policy import (
    AccountBindingUpdate,
    CapturedSearchReviewCommand,
    SearchConfiguration,
    SearchPolicyUpdate,
    StoredAccountBinding,
    StoredSearchPolicy,
)
from job_apply_pro.portals.board_adapters import BoardAdapterError
from job_apply_pro.services.search_capture_review import (
    CapturedSearchReviewResult,
    SearchCaptureReviewService,
)
from job_apply_pro.services.search_discovery import validate_browser_binding
from job_apply_pro.storage.database import SessionFactory
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.search_capture_repository import SearchCaptureRepository
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository

router = APIRouter(prefix="/search/profiles", tags=["search-configuration"])


def get_repository() -> SearchPolicyRepository:
    return SearchPolicyRepository(SessionFactory)


Repository = Annotated[SearchPolicyRepository, Depends(get_repository)]


@router.get("/{profile_id}", response_model=SearchConfiguration)
def configuration(profile_id: UUID, repository: Repository) -> SearchConfiguration:
    try:
        return repository.configuration(profile_id)
    except (LookupError, RecurringWorkflowConflictError, ValueError) as error:
        raise translate(error) from error


@router.post("/{profile_id}/binding", response_model=StoredAccountBinding)
def binding(
    profile_id: UUID,
    command: AccountBindingUpdate,
    repository: Repository,
    browser: BrowserServiceDependency,
) -> StoredAccountBinding:
    try:
        if command.binding.profile_id != profile_id:
            raise ValueError("Candidate scope mismatch")
        validate_browser_binding(command.binding, browser.list_profiles())
        return repository.save_binding(command.binding, command.expected_revision)
    except (LookupError, RecurringWorkflowConflictError, ValueError) as error:
        raise translate(error) from error


@router.post("/{profile_id}/policy", response_model=StoredSearchPolicy)
def policy(
    profile_id: UUID, command: SearchPolicyUpdate, repository: Repository
) -> StoredSearchPolicy:
    try:
        if command.policy.profile_id != profile_id:
            raise ValueError("Candidate scope mismatch")
        return repository.save_policy(command.policy, command.expected_revision)
    except (LookupError, RecurringWorkflowConflictError, ValueError) as error:
        raise translate(error) from error


def get_capture_reader() -> SearchCaptureRepository:
    return SearchCaptureRepository(SessionFactory)


CaptureRepository = Annotated[SearchCaptureRepository, Depends(get_capture_reader)]


@router.post("/{profile_id}/captured-results", response_model=CapturedSearchReviewResult)
def captured_results(
    profile_id: UUID,
    command: CapturedSearchReviewCommand,
    repository: Repository,
    captures: CaptureRepository,
) -> CapturedSearchReviewResult:
    try:
        return SearchCaptureReviewService(repository, captures).review(profile_id, command)
    except (LookupError, RecurringWorkflowConflictError, ValueError, BoardAdapterError) as error:
        raise translate(error) from error
