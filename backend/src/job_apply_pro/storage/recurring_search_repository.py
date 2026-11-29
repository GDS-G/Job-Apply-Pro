"""Transactional read-only standing authority, occurrence/budget and result ledger."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_apply_pro.domain.recurring_search import (
    RecurringSearchGrant,
    RecurringSearchListing,
    RecurringSearchOccurrence,
    recurring_search_review_fingerprint,
)
from job_apply_pro.domain.recurring_workflows import latest_due_occurrence
from job_apply_pro.domain.search_execution import (
    SearchExecutionState,
    SearchResultListing,
    SearchSessionScope,
)
from job_apply_pro.services.search_execution import fingerprint
from job_apply_pro.storage.models import CandidateProfileRow
from job_apply_pro.storage.recurring_search_models import (
    RecurringSearchGrantRow,
    RecurringSearchOccurrenceRow,
)
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.search_execution_repository import SearchExecutionRepository

Conflict = RecurringWorkflowConflictError


class RecurringSearchRepository(SearchExecutionRepository):
    def candidate_fingerprint(self, session: Session, profile_id: UUID) -> str:
        candidate = session.get(CandidateProfileRow, str(profile_id))
        if candidate is None or candidate.status != "ACTIVE":
            raise Conflict("Candidate is not active")
        return fingerprint(
            {
                "id": candidate.id,
                "contact": candidate.encrypted_contact,
                "name": candidate.display_name,
                "updated": candidate.updated_at.isoformat(),
            }
        )

    def _grant(self, row: RecurringSearchGrantRow) -> RecurringSearchGrant:
        value = RecurringSearchGrant.model_validate(
            self.cipher.decrypt_json(
                row.encrypted_payload, context=f"recurring-search-grant:{row.id}:v1"
            )
        )
        if (str(value.id), str(value.profile_id), value.state, value.revision) != (
            row.id,
            row.profile_id,
            row.state,
            row.revision,
        ):
            raise Conflict("Standing search grant integrity failed")
        if value.review_fingerprint != recurring_search_review_fingerprint(value):
            raise Conflict("Standing search review fingerprint differs")
        return value

    def _occurrence(self, row: RecurringSearchOccurrenceRow) -> RecurringSearchOccurrence:
        value = RecurringSearchOccurrence.model_validate(
            self.cipher.decrypt_json(
                row.encrypted_payload, context=f"recurring-search-occurrence:{row.id}:v1"
            )
        )
        if (value.id, str(value.grant_id), str(value.profile_id), value.state) != (
            row.id,
            row.grant_id,
            row.profile_id,
            row.state,
        ):
            raise Conflict("Search occurrence integrity failed")
        return value

    def _write_grant(self, row: RecurringSearchGrantRow, value: RecurringSearchGrant) -> None:
        row.state, row.revision = value.state, value.revision
        row.encrypted_payload = self.cipher.encrypt_json(
            value.model_dump(mode="json"), context=f"recurring-search-grant:{value.id}:v1"
        )

    def _write_occurrence(
        self, row: RecurringSearchOccurrenceRow, value: RecurringSearchOccurrence
    ) -> None:
        if len(value.model_dump_json().encode()) > 2_000_000:
            raise Conflict("Search result storage bound exceeded")
        row.state = value.state
        row.encrypted_payload = self.cipher.encrypt_json(
            value.model_dump(mode="json"), context=f"recurring-search-occurrence:{value.id}:v1"
        )

    def _grant_pins(self, session: Session, value: RecurringSearchGrant) -> None:
        from job_apply_pro.storage.models import CandidateSearchExecutionRow

        source = session.get(CandidateSearchExecutionRow, str(value.source_execution_id))
        if source is None:
            raise Conflict("Reviewed source is absent")
        execution = self._decode(source)
        self._pins(session, execution)
        if (
            execution.state != SearchExecutionState.COMPLETED
            or execution.result is None
            or execution.scope != value.scope
            or value.runtime_epoch != self.runtime_epoch
            or execution.result.authority_context.account_context_fingerprint
            != value.account_context_fingerprint
            or self.candidate_fingerprint(session, value.profile_id) != value.candidate_fingerprint
        ):
            raise Conflict("Standing search source or candidate changed")

    def create_grant(self, value: RecurringSearchGrant) -> RecurringSearchGrant:
        if value.state != "PREVIEW" or value.revision != 1:
            raise Conflict("A standing search requires explicit preview")
        with self._transaction() as session:
            self._grant_pins(session, value)
            row = RecurringSearchGrantRow(id=str(value.id), profile_id=str(value.profile_id))
            self._write_grant(row, value)
            session.add(row)
        return value

    def get_grant(self, profile_id: UUID, grant_id: UUID) -> RecurringSearchGrant:
        with self._session_factory() as session:
            row = session.get(RecurringSearchGrantRow, str(grant_id))
            if row is None or row.profile_id != str(profile_id):
                raise LookupError("Standing search was not found")
            return self._grant(row)

    def list_grants(self, profile_id: UUID | None = None) -> list[RecurringSearchGrant]:
        with self._session_factory() as session:
            query = select(RecurringSearchGrantRow).order_by(RecurringSearchGrantRow.id)
            if profile_id is not None:
                self._require_profile(session, profile_id)
                query = query.where(RecurringSearchGrantRow.profile_id == str(profile_id))
            return [self._grant(row) for row in session.scalars(query)]

    def occurrences(
        self, profile_id: UUID, grant_id: UUID | None = None
    ) -> list[RecurringSearchOccurrence]:
        with self._session_factory() as session:
            self._require_profile(session, profile_id)
            query = select(RecurringSearchOccurrenceRow).where(
                RecurringSearchOccurrenceRow.profile_id == str(profile_id)
            )
            if grant_id is not None:
                query = query.where(RecurringSearchOccurrenceRow.grant_id == str(grant_id))
            return sorted(
                [self._occurrence(row) for row in session.scalars(query)],
                key=lambda x: x.claimed_at,
                reverse=True,
            )

    def change_state(
        self,
        before: RecurringSearchGrant,
        state: str,
        reason: str | None = None,
        *,
        now: datetime | None = None,
    ) -> RecurringSearchGrant:
        now = now or datetime.now(UTC)
        if before.state == "REVOKED" or state not in {
            "ACTIVE",
            "PAUSED",
            "REVOKED",
            "HELD",
            "EXHAUSTED",
        }:
            raise Conflict("Standing search transition is not permitted")
        after = RecurringSearchGrant.model_validate(
            {
                **before.model_dump(),
                "state": state,
                "revision": before.revision + 1,
                "hold_reason": reason,
            }
        )
        with self._transaction() as session:
            row = session.get(RecurringSearchGrantRow, str(before.id))
            if row is None or self._grant(row) != before:
                raise Conflict("Standing search changed")
            if state == "ACTIVE":
                if (
                    before.state != "PREVIEW"
                    or before.review_expires_at <= now
                    or before.expires_at <= now
                ):
                    raise Conflict("A fresh standing search review is required")
                self._grant_pins(session, before)
                for other in session.scalars(
                    select(RecurringSearchGrantRow).where(
                        RecurringSearchGrantRow.profile_id == str(before.profile_id),
                        RecurringSearchGrantRow.state == "ACTIVE",
                    )
                ):
                    if self._grant(other).scope.policy.policy.id == before.scope.policy.policy.id:
                        raise Conflict("Pause the existing plan before replacing it")
            self._write_grant(row, after)
        return after

    def require_active(self, value: RecurringSearchGrant, now: datetime) -> None:
        with self._session_factory() as session:
            row = session.get(RecurringSearchGrantRow, str(value.id))
            if (
                row is None
                or self._grant(row) != value
                or value.state != "ACTIVE"
                or value.expires_at <= now
            ):
                raise Conflict("Standing search is no longer active")
            self._grant_pins(session, value)

    def claim(self, value: RecurringSearchGrant, now: datetime) -> RecurringSearchOccurrence | None:
        due = latest_due_occurrence(value.schedule, now)
        if due is None or due.scheduled_at < value.created_at:
            return None
        with self._transaction() as session:
            row = session.get(RecurringSearchGrantRow, str(value.id))
            if (
                row is None
                or self._grant(row) != value
                or value.state != "ACTIVE"
                or value.expires_at <= now
            ):
                raise Conflict("Standing search is no longer active")
            self._grant_pins(session, value)
            history = [
                self._occurrence(r)
                for r in session.scalars(
                    select(RecurringSearchOccurrenceRow).where(
                        RecurringSearchOccurrenceRow.profile_id == str(value.profile_id)
                    )
                )
            ]
            if any(
                h.state in {"CLAIMED", "UNCERTAIN"}
                and h.scope.account.binding.id == value.scope.account.binding.id
                for h in history
            ):
                raise Conflict("Prior account search outcome requires reconciliation")
            if session.get(RecurringSearchOccurrenceRow, due.id) is not None:
                return None
            if sum(h.grant_id == value.id for h in history) >= value.max_runs:
                raise Conflict("Standing search run budget exhausted")
            if sum(h.claimed_at.date() == now.date() for h in history) >= 20:
                return None
            occurrence = RecurringSearchOccurrence(
                id=due.id,
                grant_id=value.id,
                profile_id=value.profile_id,
                occurrence=due,
                scope=value.scope.model_copy(
                    update={"execution_id": uuid4(), "browser_session_id": uuid4()}
                ),
                state="CLAIMED",
                claimed_at=now,
            )
            stored = RecurringSearchOccurrenceRow(
                id=occurrence.id, grant_id=str(value.id), profile_id=str(value.profile_id)
            )
            self._write_occurrence(stored, occurrence)
            session.add(stored)
        return occurrence

    def validate_search_session(self, scope: SearchSessionScope) -> None:
        now = datetime.now(UTC)
        matches = [o for o in self.occurrences(scope.profile_id) if o.scope == scope]
        if (
            len(matches) != 1
            or matches[0].state != "CLAIMED"
            or not timedelta(0) <= now - matches[0].claimed_at <= timedelta(minutes=5)
        ):
            raise Conflict("Recurring search launch admission is unavailable")
        grant = self.get_grant(scope.profile_id, matches[0].grant_id)
        self.require_active(grant, now)

    def finish(
        self,
        value: RecurringSearchGrant,
        occurrence: RecurringSearchOccurrence,
        *,
        state: str,
        listings: list[SearchResultListing] | None = None,
        page_fingerprint: str | None = None,
        truncated: bool = False,
        reason: str | None = None,
        now: datetime | None = None,
    ) -> RecurringSearchOccurrence:
        now = now or datetime.now(UTC)
        if state not in {"COMPLETED", "HELD", "UNCERTAIN"}:
            raise Conflict("Unknown occurrence terminal state")
        with self._transaction() as session:
            row = session.get(RecurringSearchOccurrenceRow, occurrence.id)
            if row is None or self._occurrence(row) != occurrence or occurrence.state != "CLAIMED":
                raise Conflict("Occurrence was already consumed")
            if state == "COMPLETED":
                grant_row = session.get(RecurringSearchGrantRow, str(value.id))
                if (
                    grant_row is None
                    or self._grant(grant_row) != value
                    or value.state != "ACTIVE"
                    or value.expires_at <= now
                ):
                    raise Conflict("Standing search changed before result persistence")
                self._grant_pins(session, value)
            seen = {
                item.canonical_identity
                for r in session.scalars(
                    select(RecurringSearchOccurrenceRow).where(
                        RecurringSearchOccurrenceRow.profile_id == str(value.profile_id)
                    )
                )
                for item in self._occurrence(r).listings
                if item.disposition in {"NEW_ELIGIBLE", "DUPLICATE"}
            }
            if len(listings or []) > value.max_results_per_run:
                raise Conflict("Standing search result budget exceeded")
            results: list[RecurringSearchListing] = []
            for item in listings or []:
                identity = fingerprint(
                    {"profile_id": str(value.profile_id), "url": item.evidence.canonical_url}
                )
                outcome = item.assessment.outcome.value
                disposition = (
                    "UNKNOWN"
                    if outcome == "UNKNOWN"
                    else "NO_MATCH"
                    if outcome == "NO_MATCH"
                    else "DUPLICATE"
                    if identity in seen
                    else "NEW_ELIGIBLE"
                )
                results.append(
                    RecurringSearchListing.model_validate(
                        {
                            **item.model_dump(),
                            "canonical_identity": identity,
                            "disposition": disposition,
                        }
                    )
                )
                if disposition == "NEW_ELIGIBLE":
                    seen.add(identity)
            result = RecurringSearchOccurrence.model_validate(
                {
                    **occurrence.model_dump(),
                    "state": state,
                    "completed_at": now,
                    "listings": results,
                    "page_fingerprint": page_fingerprint,
                    "truncated": truncated,
                    "hold_reason": reason,
                }
            )
            self._write_occurrence(row, result)
        return result
