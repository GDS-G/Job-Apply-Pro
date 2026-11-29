"""Explicit local shortlist writes. No browser, provider or application creation."""

import hashlib
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_apply_pro.domain.board_discovery import BOARD_REVIEWED_SOURCES, BoardSavedJobReview
from job_apply_pro.domain.job_discovery import LINKEDIN_SOURCE, LinkedInSavedJobReview
from job_apply_pro.domain.job_readiness import JobReadinessError
from job_apply_pro.domain.recurring_preparation import (
    RecurringPreparation,
    RecurringPreparationCommand,
    RecurringPreparationView,
    validate_preparation_source,
)
from job_apply_pro.domain.recurring_search import RecurringSearchGrant, RecurringSearchOccurrence
from job_apply_pro.services.search_execution import fingerprint
from job_apply_pro.storage.job_readiness_repository import JobReadinessRepository
from job_apply_pro.storage.models import ApplicationRow, JobRow
from job_apply_pro.storage.recurring_preparation_models import RecurringPreparationRow
from job_apply_pro.storage.recurring_search_models import (
    RecurringSearchGrantRow,
    RecurringSearchOccurrenceRow,
)
from job_apply_pro.storage.recurring_search_repository import Conflict, RecurringSearchRepository


class RecurringPreparationRepository(RecurringSearchRepository):
    def _source(
        self, session: Session, profile_id: UUID, occurrence_id: str
    ) -> tuple[RecurringSearchOccurrence, RecurringSearchGrant]:
        row = session.get(RecurringSearchOccurrenceRow, occurrence_id)
        if row is None or row.profile_id != str(profile_id):
            raise LookupError("Recurring search result was not found")
        occurrence = self._occurrence(row)
        grant_row = session.get(RecurringSearchGrantRow, str(occurrence.grant_id))
        if grant_row is None:
            raise Conflict("Recurring search provenance is unavailable")
        return occurrence, self._grant(grant_row)

    def _read(self, session: Session, row: RecurringPreparationRow) -> RecurringPreparation:
        value = RecurringPreparation.model_validate(
            self.cipher.decrypt_json(
                row.encrypted_payload, context=f"recurring-preparation:{row.id}:v1"
            )
        )
        if (
            str(value.id),
            str(value.profile_id),
            value.occurrence_id,
            value.listing.canonical_identity,
        ) != (row.id, row.profile_id, row.occurrence_id, row.canonical_identity):
            raise Conflict("Preparation identity changed")
        validate_preparation_source(
            value, *self._source(session, value.profile_id, value.occurrence_id)
        )
        return value

    def _view(self, session: Session, value: RecurringPreparation) -> RecurringPreparationView:
        # A link is not a readiness assertion. Only expose a same-candidate workspace
        # whose immutable full posting and stored Job fields still agree.
        matches = session.scalars(
            select(ApplicationRow)
            .join(JobRow, ApplicationRow.job_id == JobRow.id)
            .where(
                ApplicationRow.profile_id == str(value.profile_id),
                JobRow.source_url == value.listing.evidence.canonical_url,
                JobRow.source.in_({LINKEDIN_SOURCE, *BOARD_REVIEWED_SOURCES}),
            )
        ).all()
        workflows = []
        repo = JobReadinessRepository(session, self.cipher)
        for application in matches:
            try:
                _, job = repo.application_job(application.id)
                source = repo.source(job.id)
            except (JobReadinessError, ValueError):
                continue
            if isinstance(source, (LinkedInSavedJobReview, BoardSavedJobReview)) and (
                job.title == source.title
                and job.employer == source.employer
                and job.location == source.location
                and job.source_url == source.source_url
                and job.external_id == source.external_id
                and job.description_hash == hashlib.sha256(source.description.encode()).hexdigest()
                and getattr(source, "portal", "LINKEDIN") == value.listing.evidence.portal
            ):
                workflows.append(application.workflow_id)
        return RecurringPreparationView(
            preparation=value, reviewed_workflow_id=workflows[0] if len(workflows) == 1 else None
        )

    def prepare(
        self, profile_id: UUID, command: RecurringPreparationCommand
    ) -> RecurringPreparationView:
        with self._transaction() as session:
            self.candidate_fingerprint(session, profile_id)  # Require an existing active candidate.
            occurrence, grant = self._source(session, profile_id, command.occurrence_id)
            listing = next(
                (
                    item
                    for item in occurrence.listings
                    if item.canonical_identity == command.canonical_identity
                ),
                None,
            )
            if listing is None or occurrence.page_fingerprint != command.expected_page_fingerprint:
                raise Conflict("Search result changed; reload its evidence")
            value = RecurringPreparation(
                id=uuid4(),
                profile_id=profile_id,
                occurrence_id=occurrence.id,
                grant_id=grant.id,
                listing=listing,
                source_fingerprint=fingerprint(occurrence.model_dump(mode="json")),
                created_at=datetime.now(UTC),
            )
            validate_preparation_source(value, occurrence, grant)
            previous = session.scalar(
                select(RecurringPreparationRow).where(
                    RecurringPreparationRow.profile_id == str(profile_id),
                    RecurringPreparationRow.canonical_identity == command.canonical_identity,
                )
            )
            if previous is not None:
                return self._view(session, self._read(session, previous))
            session.add(
                RecurringPreparationRow(
                    id=str(value.id),
                    profile_id=str(profile_id),
                    occurrence_id=value.occurrence_id,
                    canonical_identity=listing.canonical_identity,
                    encrypted_payload=self.cipher.encrypt_json(
                        value.model_dump(mode="json"),
                        context=f"recurring-preparation:{value.id}:v1",
                    ),
                )
            )
            return self._view(session, value)

    def list_preparations(
        self, profile_id: UUID, *, limit: int = 100
    ) -> list[RecurringPreparationView]:
        if not 1 <= limit <= 100:
            raise ValueError("Preparation limit must be between one and 100")
        with self._session_factory() as session:
            self._require_profile(session, profile_id)
            rows = session.scalars(
                select(RecurringPreparationRow)
                .where(RecurringPreparationRow.profile_id == str(profile_id))
                .order_by(RecurringPreparationRow.id)
                .limit(limit)
            ).all()
            return [self._view(session, self._read(session, row)) for row in rows]
