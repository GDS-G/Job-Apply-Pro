"""Local shortlist evidence only; never a posting review or application authority."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from job_apply_pro.domain.recurring_search import (
    RecurringSearchGrant,
    RecurringSearchListing,
    RecurringSearchOccurrence,
)
from job_apply_pro.domain.recurring_workflows import latest_due_occurrence, require_aware
from job_apply_pro.domain.search_policy import StrictModel
from job_apply_pro.services.search_execution import fingerprint


class RecurringPreparationCommand(StrictModel):
    occurrence_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    canonical_identity: str = Field(pattern=r"^[a-f0-9]{64}$")
    expected_page_fingerprint: str = Field(min_length=1, max_length=200)


class RecurringPreparation(StrictModel):
    id: UUID
    profile_id: UUID
    occurrence_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    grant_id: UUID
    listing: RecurringSearchListing
    source_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    created_at: datetime
    state: Literal["NEEDS_FULL_POSTING"] = "NEEDS_FULL_POSTING"
    applications_created: Literal[0] = 0
    _aware = field_validator("created_at")(require_aware)


class RecurringPreparationView(StrictModel):
    preparation: RecurringPreparation
    reviewed_workflow_id: str | None = None
    notice: str = (
        "Saved locally from historical search evidence. A full posting capture and import "
        "are required before qualification, documents or application review. "
        "No browser opened, application created or permission granted."
    )


def validate_preparation_source(
    value: RecurringPreparation, occurrence: RecurringSearchOccurrence, grant: RecurringSearchGrant
) -> None:
    if (
        occurrence.state != "COMPLETED"
        or value.profile_id != occurrence.profile_id
        or value.occurrence_id != occurrence.id
        or value.grant_id != occurrence.grant_id
        or grant.id != occurrence.grant_id
        or grant.profile_id != occurrence.profile_id
        or grant.scope.policy != occurrence.scope.policy
        or grant.scope.account != occurrence.scope.account
        or occurrence.scope.execution_id == grant.scope.execution_id
        or occurrence.scope.browser_session_id == grant.scope.browser_session_id
        or latest_due_occurrence(grant.schedule, occurrence.claimed_at) != occurrence.occurrence
        or not grant.created_at
        <= occurrence.occurrence.scheduled_at
        <= occurrence.claimed_at
        < grant.expires_at
        or len(occurrence.listings) > grant.max_results_per_run
        or value.listing not in occurrence.listings
        or value.listing.disposition not in {"NEW_ELIGIBLE", "DUPLICATE"}
        or not value.listing.assessment.eligible
        or occurrence.completed_at is None
        or value.created_at < occurrence.completed_at
        or value.source_fingerprint != fingerprint(occurrence.model_dump(mode="json"))
    ):
        raise ValueError("Local preparation provenance differs")
