"""Durable admission for the offline recurring-workflow coordinator.

No executor, provider, timer, or application side effect is created here. Every
claim/reservation commits independently before the caller may perform its next
fixture action. Reserved/unfinished work is deliberately never auto-released.
"""

import hashlib
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from job_apply_pro.domain.recurring_workflows import (
    DailyWorkflowSchedule,
    OfflineRunSummary,
    PlannedOccurrence,
    ProfileDispatchBudget,
    latest_due_occurrence,
    require_aware,
)
from job_apply_pro.services.recurring_workflows import DispatchAdmission, OccurrenceClaim
from job_apply_pro.storage.models import (
    CandidateProfileRow,
    RecurringWorkflowBudgetRow,
    RecurringWorkflowOccurrenceRow,
    RecurringWorkflowReservationRow,
    RecurringWorkflowScheduleRow,
)


class RecurringWorkflowConflictError(RuntimeError):
    """Stored configuration/ownership changed; inspect rather than retry blindly."""


@dataclass(frozen=True)
class StoredWorkflowSchedule:
    policy: DailyWorkflowSchedule
    revision: int


class RecurringWorkflowRepository:
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    @contextmanager
    def _transaction(self) -> Iterator[Session]:
        with self._session_factory() as session:
            try:
                # This increment deliberately qualifies only the product's local
                # SQLite store. Other engines need explicit concurrency evidence.
                if session.get_bind().dialect.name != "sqlite":
                    raise RecurringWorkflowConflictError("Only local SQLite admission is supported")
                session.execute(text("BEGIN IMMEDIATE"))
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise

    @staticmethod
    def _require_profile(session: Session, profile_id: UUID) -> None:
        # Metadata-only existence check; never decrypt candidate material.
        if (
            session.scalar(
                select(CandidateProfileRow.id).where(CandidateProfileRow.id == str(profile_id))
            )
            is None
        ):
            raise LookupError("Candidate profile was not found")

    def save_schedule(
        self, policy: DailyWorkflowSchedule, *, expected_revision: int
    ) -> StoredWorkflowSchedule:
        if expected_revision < 0:
            raise ValueError("An expected configuration revision is required")
        with self._transaction() as session:
            self._require_profile(session, policy.profile_id)
            # Persist only references that currently belong to this candidate.
            # Saving still grants no discovery/browser execution authority.
            from job_apply_pro.domain.search_policy import SearchPolicy
            from job_apply_pro.storage.models import CandidateSearchPolicyRow

            if len({ref.policy_id for ref in policy.search_policies}) != len(
                policy.search_policies
            ):
                raise ValueError("Duplicate search policy reference")
            for ref in policy.search_policies:
                search = session.get(CandidateSearchPolicyRow, str(ref.policy_id))
                if (
                    search is None
                    or search.profile_id != str(policy.profile_id)
                    or search.revision != ref.revision
                ):
                    raise RecurringWorkflowConflictError("Search policy reference changed")
                value = SearchPolicy.model_validate(search.policy_json)
                if value.id != ref.policy_id or value.profile_id != policy.profile_id:
                    raise RecurringWorkflowConflictError("Search policy scope changed")
            row = session.get(RecurringWorkflowScheduleRow, str(policy.id))
            if row is None:
                if expected_revision != 0:
                    raise RecurringWorkflowConflictError("Schedule configuration changed")
                row = RecurringWorkflowScheduleRow(
                    id=str(policy.id),
                    profile_id=str(policy.profile_id),
                    revision=1,
                    policy_json=policy.model_dump(mode="json"),
                )
                session.add(row)
            else:
                if row.profile_id != str(policy.profile_id) or row.revision != expected_revision:
                    raise RecurringWorkflowConflictError("Schedule configuration changed")
                row.revision += 1
                row.policy_json = policy.model_dump(mode="json")
            result = StoredWorkflowSchedule(policy, row.revision)
        return result

    def get_schedule(self, profile_id: UUID, schedule_id: UUID) -> StoredWorkflowSchedule | None:
        with self._session_factory() as session:
            row = session.scalar(
                select(RecurringWorkflowScheduleRow).where(
                    RecurringWorkflowScheduleRow.id == str(schedule_id),
                    RecurringWorkflowScheduleRow.profile_id == str(profile_id),
                )
            )
            if row is None:
                return None
            policy = DailyWorkflowSchedule.model_validate(row.policy_json)
            if policy.profile_id != profile_id or policy.id != schedule_id:
                raise RecurringWorkflowConflictError("Stored schedule scope is invalid")
            return StoredWorkflowSchedule(policy, row.revision)

    def list_schedules(self, profile_id: UUID) -> list[StoredWorkflowSchedule]:
        with self._session_factory() as session:
            self._require_profile(session, profile_id)
            rows = session.scalars(
                select(RecurringWorkflowScheduleRow)
                .where(RecurringWorkflowScheduleRow.profile_id == str(profile_id))
                .order_by(RecurringWorkflowScheduleRow.id)
            ).all()
            result = []
            for row in rows:
                policy = DailyWorkflowSchedule.model_validate(row.policy_json)
                if policy.profile_id != profile_id or str(policy.id) != row.id:
                    raise RecurringWorkflowConflictError("Stored schedule scope is invalid")
                result.append(StoredWorkflowSchedule(policy, row.revision))
            return result

    def set_profile_budget(
        self, profile_id: UUID, daily_cap: int, *, expected_revision: int
    ) -> ProfileDispatchBudget:
        if expected_revision < 0:
            raise ValueError("An expected budget revision is required")
        policy = ProfileDispatchBudget(
            profile_id=profile_id,
            revision=expected_revision + 1,
            max_dispatches_per_utc_day=daily_cap,
        )
        with self._transaction() as session:
            self._require_profile(session, profile_id)
            row = session.get(RecurringWorkflowBudgetRow, str(profile_id))
            if row is None:
                if expected_revision != 0:
                    raise RecurringWorkflowConflictError("Profile budget changed")
                session.add(
                    RecurringWorkflowBudgetRow(
                        profile_id=str(profile_id),
                        revision=1,
                        daily_cap=daily_cap,
                    )
                )
            else:
                if row.revision != expected_revision:
                    raise RecurringWorkflowConflictError("Profile budget changed")
                row.revision = policy.revision
                row.daily_cap = daily_cap
        return policy

    def profile_budget(self, profile_id: UUID) -> ProfileDispatchBudget | None:
        with self._session_factory() as session:
            row = session.get(RecurringWorkflowBudgetRow, str(profile_id))
            return (
                ProfileDispatchBudget(
                    profile_id=profile_id,
                    revision=row.revision,
                    max_dispatches_per_utc_day=row.daily_cap,
                )
                if row is not None
                else None
            )

    @staticmethod
    def _assert_occurrence(occurrence: PlannedOccurrence) -> None:
        require_aware(occurrence.scheduled_at)
        identity = (
            f"{occurrence.schedule_id}:{occurrence.profile_id}:{occurrence.local_date.isoformat()}"
        )
        if hashlib.sha256(identity.encode("ascii")).hexdigest() != occurrence.id:
            raise RecurringWorkflowConflictError("Occurrence identity is invalid")

    @staticmethod
    def _matches(left: PlannedOccurrence, right: PlannedOccurrence) -> bool:
        return (left.id, left.schedule_id, left.profile_id, left.local_date) == (
            right.id,
            right.schedule_id,
            right.profile_id,
            right.local_date,
        )

    @classmethod
    def _stored_occurrence(cls, row: RecurringWorkflowOccurrenceRow) -> PlannedOccurrence:
        stored = PlannedOccurrence.model_validate(row.occurrence_json)
        cls._assert_occurrence(stored)
        if (row.id, row.schedule_id, row.profile_id, row.local_date) != (
            stored.id,
            str(stored.schedule_id),
            str(stored.profile_id),
            stored.local_date,
        ):
            raise RecurringWorkflowConflictError("Stored occurrence scope is invalid")
        return stored

    def claim_occurrence(self, occurrence: PlannedOccurrence) -> OccurrenceClaim:
        self._assert_occurrence(occurrence)
        with self._transaction() as session:
            previous = session.get(RecurringWorkflowOccurrenceRow, occurrence.id)
            if previous is not None:
                stored = self._stored_occurrence(previous)
                if not self._matches(stored, occurrence):
                    raise RecurringWorkflowConflictError("Stored occurrence scope is invalid")
                summary = (
                    OfflineRunSummary.model_validate(previous.summary_json)
                    if previous.summary_json is not None
                    else None
                )
                if summary is not None and not self._matches(summary.occurrence, stored):
                    raise RecurringWorkflowConflictError("Stored summary scope is invalid")
                return OccurrenceClaim(None, summary)
            configuration = session.get(RecurringWorkflowScheduleRow, str(occurrence.schedule_id))
            if configuration is None or configuration.profile_id != str(occurrence.profile_id):
                raise RecurringWorkflowConflictError(
                    "Schedule is not configured for this candidate"
                )
            policy = DailyWorkflowSchedule.model_validate(configuration.policy_json)
            if (
                not policy.enabled
                or policy.profile_id != occurrence.profile_id
                or policy.id != occurrence.schedule_id
            ):
                raise RecurringWorkflowConflictError("Schedule is paused or changed")
            expected = latest_due_occurrence(policy, occurrence.scheduled_at)
            if expected != occurrence:
                raise RecurringWorkflowConflictError("Occurrence does not match current cadence")
            owner = str(uuid4())
            session.add(
                RecurringWorkflowOccurrenceRow(
                    id=occurrence.id,
                    schedule_id=str(occurrence.schedule_id),
                    profile_id=str(occurrence.profile_id),
                    local_date=occurrence.local_date,
                    schedule_revision=configuration.revision,
                    owner_token=owner,
                    occurrence_json=occurrence.model_dump(mode="json"),
                    summary_json=None,
                )
            )
        return OccurrenceClaim(owner)

    def reserve_dispatch(
        self,
        occurrence_id: str,
        owner_token: str,
        profile_id: UUID,
        canonical_identity: str,
        budget_at: datetime,
        budget_revision: int,
    ) -> DispatchAdmission:
        budget_at = require_aware(budget_at)
        if re.fullmatch(r"[a-f0-9]{64}", canonical_identity) is None:
            raise ValueError("A normalized canonical identity is required")
        with self._transaction() as session:
            occurrence = session.get(RecurringWorkflowOccurrenceRow, occurrence_id)
            if (
                occurrence is None
                or occurrence.profile_id != str(profile_id)
                or occurrence.owner_token != owner_token
                or occurrence.summary_json is not None
            ):
                raise RecurringWorkflowConflictError("Occurrence ownership is not valid")
            schedule = session.get(RecurringWorkflowScheduleRow, occurrence.schedule_id)
            if (
                schedule is None
                or schedule.revision != occurrence.schedule_revision
                or not DailyWorkflowSchedule.model_validate(schedule.policy_json).enabled
            ):
                raise RecurringWorkflowConflictError("Schedule is paused or changed")
            budget = session.get(RecurringWorkflowBudgetRow, str(profile_id))
            if budget is None or budget.revision != budget_revision:
                return DispatchAdmission.BUDGET_CHANGED
            duplicate = session.scalar(
                select(RecurringWorkflowReservationRow.id).where(
                    RecurringWorkflowReservationRow.profile_id == str(profile_id),
                    RecurringWorkflowReservationRow.canonical_identity == canonical_identity,
                )
            )
            if duplicate is not None:
                return DispatchAdmission.DUPLICATE
            count = (
                session.scalar(
                    select(func.count())
                    .select_from(RecurringWorkflowReservationRow)
                    .where(
                        RecurringWorkflowReservationRow.profile_id == str(profile_id),
                        RecurringWorkflowReservationRow.budget_day == budget_at.date(),
                    )
                )
                or 0
            )
            if count >= budget.daily_cap:
                return DispatchAdmission.DAILY_CAP
            session.add(
                RecurringWorkflowReservationRow(
                    id=str(uuid4()),
                    occurrence_id=occurrence_id,
                    profile_id=str(profile_id),
                    canonical_identity=canonical_identity,
                    budget_day=budget_at.date(),
                    reserved_at=budget_at,
                )
            )
        return DispatchAdmission.RESERVED

    def complete_occurrence(
        self, occurrence_id: str, owner_token: str, summary: OfflineRunSummary
    ) -> bool:
        summary = OfflineRunSummary.model_validate(summary)
        self._assert_occurrence(summary.occurrence)
        require_aware(summary.observed_at)
        with self._transaction() as session:
            occurrence = session.get(RecurringWorkflowOccurrenceRow, occurrence_id)
            if (
                occurrence is None
                or occurrence.owner_token != owner_token
                or occurrence.summary_json is not None
            ):
                return False
            stored = self._stored_occurrence(occurrence)
            if occurrence_id != summary.occurrence.id or not self._matches(
                stored, summary.occurrence
            ):
                raise RecurringWorkflowConflictError("Completion scope does not match its claim")
            occurrence.summary_json = summary.model_dump(mode="json")
        return True

    def list_summaries(self, profile_id: UUID, *, limit: int = 50) -> list[OfflineRunSummary]:
        if not 1 <= limit <= 100:
            raise ValueError("Summary limit must be between one and 100")
        with self._session_factory() as session:
            rows = session.scalars(
                select(RecurringWorkflowOccurrenceRow)
                .where(
                    RecurringWorkflowOccurrenceRow.profile_id == str(profile_id),
                    RecurringWorkflowOccurrenceRow.summary_json.is_not(None),
                )
                .order_by(
                    RecurringWorkflowOccurrenceRow.local_date.desc(),
                    RecurringWorkflowOccurrenceRow.id,
                )
                .limit(limit)
            ).all()
            summaries = []
            for row in rows:
                stored = self._stored_occurrence(row)
                summary = OfflineRunSummary.model_validate(row.summary_json)
                if stored.profile_id != profile_id or not self._matches(summary.occurrence, stored):
                    raise RecurringWorkflowConflictError("Stored summary scope is invalid")
                summaries.append(summary)
            return summaries
