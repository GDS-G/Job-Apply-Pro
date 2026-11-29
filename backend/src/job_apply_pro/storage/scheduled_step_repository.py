"""Transactional single-step authority and admission; no provider calls here."""

import hashlib
import json
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from job_apply_pro.domain.recurring_workflows import (
    DailyWorkflowSchedule,
    latest_due_occurrence,
    require_aware,
)
from job_apply_pro.domain.scheduled_steps import (
    ScheduledStepGrant,
    ScheduledStepGrantRequest,
    ScheduledStepReport,
)
from job_apply_pro.storage.models import (
    ApplicationRow,
    CandidateProfileRow,
    JobDiscoverySnapshotRow,
    JobRow,
    RecurringWorkflowBudgetRow,
    RecurringWorkflowOccurrenceRow,
    RecurringWorkflowReservationRow,
    RecurringWorkflowScheduleRow,
    ScheduledStepAttemptRow,
    ScheduledStepGrantRow,
    SupervisedPortalRunRow,
)
from job_apply_pro.storage.recurring_workflow_repository import (
    RecurringWorkflowConflictError,
    RecurringWorkflowRepository,
)


class ScheduledStepRepository(RecurringWorkflowRepository):
    @staticmethod
    def _source(session: Session, request: ScheduledStepGrantRequest) -> str:
        profile = session.get(CandidateProfileRow, str(request.profile_id))
        if profile is None or profile.status != "ACTIVE":
            raise RecurringWorkflowConflictError("Candidate profile is not active")
        application = session.get(ApplicationRow, request.approval.application_id)
        if application is None or application.profile_id != str(request.profile_id):
            raise RecurringWorkflowConflictError("Application candidate scope changed")
        run = session.get(SupervisedPortalRunRow, request.approval.run_id)
        if run is None or run.workflow_id != application.workflow_id:
            raise RecurringWorkflowConflictError(
                "Supervised run does not match application workflow"
            )
        job = session.get(JobRow, application.job_id)
        source = session.get(JobDiscoverySnapshotRow, application.job_id)
        if (
            job is None
            or source is None
            or source.review_fingerprint != request.source_review_fingerprint
        ):
            raise RecurringWorkflowConflictError("Reviewed job source changed or is missing")
        # Same source/external id is the existing jobs unique key. Include the
        # namespace to prevent ambiguous string concatenations and title guesses.
        return hashlib.sha256(
            json.dumps([job.source, job.external_id], separators=(",", ":")).encode()
        ).hexdigest()

    @staticmethod
    def _configuration(
        session: Session, request: ScheduledStepGrantRequest
    ) -> DailyWorkflowSchedule:
        row = session.get(RecurringWorkflowScheduleRow, str(request.schedule_id))
        budget = session.get(RecurringWorkflowBudgetRow, str(request.profile_id))
        if (
            row is None
            or row.profile_id != str(request.profile_id)
            or row.revision != request.schedule_revision
        ):
            raise RecurringWorkflowConflictError("Schedule changed")
        policy = DailyWorkflowSchedule.model_validate(row.policy_json)
        if (
            policy.id != request.schedule_id
            or policy.profile_id != request.profile_id
            or not policy.enabled
        ):
            raise RecurringWorkflowConflictError("Schedule is paused or scoped incorrectly")
        if budget is None or budget.revision != request.budget_revision or budget.daily_cap == 0:
            raise RecurringWorkflowConflictError("Budget changed or is disabled")
        return policy

    @staticmethod
    def _grant(row: ScheduledStepGrantRow) -> ScheduledStepGrant:
        grant = ScheduledStepGrant.model_validate(row.grant_json)
        if (
            str(grant.request.id),
            str(grant.request.profile_id),
            str(grant.request.schedule_id),
            grant.request.approval.application_id,
            grant.revision,
            grant.revoked,
        ) != (
            row.id,
            row.profile_id,
            row.schedule_id,
            row.application_id,
            row.revision,
            row.revoked,
        ):
            raise RecurringWorkflowConflictError("Stored grant scope is invalid")
        return grant

    def issue(self, request: ScheduledStepGrantRequest, now: datetime) -> ScheduledStepGrant:
        now = require_aware(now)
        if not now < request.expires_at <= now + timedelta(days=7):
            raise ValueError("Grant must expire within seven days")
        with self._transaction() as session:
            self._configuration(session, request)
            canonical = self._source(session, request)
            if session.get(ScheduledStepGrantRow, str(request.id)) is not None:
                raise RecurringWorkflowConflictError("Grant already exists")
            grant = ScheduledStepGrant(
                request=request, revision=1, canonical_identity=canonical, issued_at=now
            )
            session.add(
                ScheduledStepGrantRow(
                    id=str(request.id),
                    profile_id=str(request.profile_id),
                    schedule_id=str(request.schedule_id),
                    application_id=request.approval.application_id,
                    revision=1,
                    revoked=False,
                    grant_json=grant.model_dump(mode="json"),
                )
            )
        return grant

    def get_grant(self, profile_id: UUID, grant_id: UUID) -> ScheduledStepGrant:
        with self._session_factory() as session:
            row = session.get(ScheduledStepGrantRow, str(grant_id))
            if row is None or row.profile_id != str(profile_id):
                raise LookupError("Scheduled step grant was not found")
            return self._grant(row)

    def revoke(
        self, profile_id: UUID, grant_id: UUID, expected_revision: int
    ) -> ScheduledStepGrant:
        return self.retire(
            profile_id, grant_id, expected_revision, "USER_REVOKED", require_unconsumed=False
        )

    def retire(
        self,
        profile_id: UUID,
        grant_id: UUID,
        expected_revision: int,
        reason: str,
        *,
        require_unconsumed: bool = True,
    ) -> ScheduledStepGrant:
        with self._transaction() as session:
            row = session.get(ScheduledStepGrantRow, str(grant_id))
            if row is None or row.profile_id != str(profile_id):
                raise LookupError("Scheduled step grant was not found")
            grant = self._grant(row)
            if grant.revision != expected_revision:
                raise RecurringWorkflowConflictError("Grant revision changed")
            if (
                require_unconsumed
                and session.get(ScheduledStepAttemptRow, str(grant_id)) is not None
            ):
                raise RecurringWorkflowConflictError("Consumed grant cannot be retired by polling")
            if not grant.revoked:
                grant = ScheduledStepGrant.model_validate(
                    {
                        **grant.model_dump(),
                        "revoked": True,
                        "revision": grant.revision + 1,
                        "retirement_reason": reason,
                    }
                )
                row.revoked = True
                row.revision = grant.revision
                row.grant_json = grant.model_dump(mode="json")
        return grant

    def admit(
        self, profile_id: UUID, grant_id: UUID, expected_revision: int, now: datetime
    ) -> tuple[ScheduledStepGrant, str, ScheduledStepReport]:
        now = require_aware(now)
        with self._transaction() as session:
            row = session.get(ScheduledStepGrantRow, str(grant_id))
            if row is None or row.profile_id != str(profile_id):
                raise LookupError("Scheduled step grant was not found")
            grant = self._grant(row)
            if (
                grant.revoked
                or grant.revision != expected_revision
                or grant.request.expires_at <= now
            ):
                raise RecurringWorkflowConflictError("Grant revoked, expired or changed")
            policy = self._configuration(session, grant.request)
            if self._source(session, grant.request) != grant.canonical_identity:
                raise RecurringWorkflowConflictError("Canonical job source changed")
            if session.get(ScheduledStepAttemptRow, str(grant_id)) is not None:
                raise RecurringWorkflowConflictError("Step already admitted; do not retry")
            occurrence = latest_due_occurrence(policy, now)
            if occurrence is None:
                raise RecurringWorkflowConflictError("Schedule is not due")
            previous = session.get(RecurringWorkflowOccurrenceRow, occurrence.id)
            if previous is None:
                session.add(
                    RecurringWorkflowOccurrenceRow(
                        id=occurrence.id,
                        schedule_id=str(policy.id),
                        profile_id=str(profile_id),
                        local_date=occurrence.local_date,
                        schedule_revision=grant.request.schedule_revision,
                        owner_token=str(uuid4()),
                        occurrence_json=occurrence.model_dump(mode="json"),
                        summary_json=None,
                    )
                )
                session.flush()
            elif (
                previous.summary_json is not None
                or previous.schedule_revision != grant.request.schedule_revision
                or self._stored_occurrence(previous) != occurrence
            ):
                raise RecurringWorkflowConflictError(
                    "Occurrence belongs to a different or completed run"
                )
            reservation = session.scalar(
                select(RecurringWorkflowReservationRow).where(
                    RecurringWorkflowReservationRow.profile_id == str(profile_id),
                    RecurringWorkflowReservationRow.canonical_identity == grant.canonical_identity,
                )
            )
            if reservation is None:
                occurrence_jobs = (
                    session.scalar(
                        select(func.count())
                        .select_from(RecurringWorkflowReservationRow)
                        .where(RecurringWorkflowReservationRow.occurrence_id == occurrence.id)
                    )
                    or 0
                )
                if occurrence_jobs >= policy.max_jobs_per_run:
                    raise RecurringWorkflowConflictError("Per-run job limit reached")
                # An existing unfinished offline claim cannot become production authority.
                if (
                    previous is not None
                    and session.scalar(
                        select(ScheduledStepAttemptRow.grant_id)
                        .where(ScheduledStepAttemptRow.occurrence_id == occurrence.id)
                        .limit(1)
                    )
                    is None
                ):
                    raise RecurringWorkflowConflictError(
                        "Existing occurrence ownership is uncertain"
                    )
                count = (
                    session.scalar(
                        select(func.count())
                        .select_from(RecurringWorkflowReservationRow)
                        .where(
                            RecurringWorkflowReservationRow.profile_id == str(profile_id),
                            RecurringWorkflowReservationRow.budget_day == now.date(),
                        )
                    )
                    or 0
                )
                budget = session.get(RecurringWorkflowBudgetRow, str(profile_id))
                if budget is None or count >= budget.daily_cap:
                    raise RecurringWorkflowConflictError("Daily job budget exhausted")
                session.add(
                    RecurringWorkflowReservationRow(
                        id=str(uuid4()),
                        occurrence_id=occurrence.id,
                        profile_id=str(profile_id),
                        canonical_identity=grant.canonical_identity,
                        budget_day=now.date(),
                        reserved_at=now,
                    )
                )
            elif reservation.occurrence_id != occurrence.id:
                raise RecurringWorkflowConflictError(
                    "Canonical job already reserved in another occurrence"
                )
            elif not session.scalar(
                select(ScheduledStepAttemptRow.grant_id)
                .join(
                    ScheduledStepGrantRow,
                    ScheduledStepGrantRow.id == ScheduledStepAttemptRow.grant_id,
                )
                .where(
                    ScheduledStepAttemptRow.occurrence_id == occurrence.id,
                    ScheduledStepGrantRow.application_id == grant.request.approval.application_id,
                )
                .limit(1)
            ):
                raise RecurringWorkflowConflictError(
                    "Canonical reservation belongs to another application"
                )
            attempts = session.execute(
                select(ScheduledStepAttemptRow, ScheduledStepGrantRow)
                .join(
                    ScheduledStepGrantRow,
                    ScheduledStepGrantRow.id == ScheduledStepAttemptRow.grant_id,
                )
                .where(
                    ScheduledStepGrantRow.application_id == grant.request.approval.application_id
                )
            ).all()
            if len(attempts) >= 20:
                raise RecurringWorkflowConflictError("Bounded step limit reached")
            for attempt, old_row in attempts:
                report = self._report(attempt)
                old = self._grant(old_row)
                if report.status != "VERIFIED_CAPTURE_REQUIRED" or (
                    old.request.approval.review_page_fingerprint
                    == grant.request.approval.review_page_fingerprint
                    and old.request.approval.control_key == grant.request.approval.control_key
                ):
                    raise RecurringWorkflowConflictError(
                        "Capture or reconcile previous step before continuing"
                    )
            owner = str(uuid4())
            report = ScheduledStepReport(
                grant_id=grant_id, occurrence_id=occurrence.id, status="ADMITTED", observed_at=now
            )
            session.add(
                ScheduledStepAttemptRow(
                    grant_id=str(grant_id),
                    occurrence_id=occurrence.id,
                    owner_token=owner,
                    report_json=report.model_dump(mode="json"),
                )
            )
        return grant, owner, report

    def complete(self, profile_id: UUID, owner: str, report: ScheduledStepReport) -> None:
        if report.status == "ADMITTED":
            raise ValueError("A terminal step report is required")
        with self._transaction() as session:
            grant = session.get(ScheduledStepGrantRow, str(report.grant_id))
            row = session.get(ScheduledStepAttemptRow, str(report.grant_id))
            if (
                grant is None
                or grant.profile_id != str(profile_id)
                or row is None
                or row.owner_token != owner
                or row.occurrence_id != report.occurrence_id
                or ScheduledStepReport.model_validate(row.report_json).status != "ADMITTED"
            ):
                raise RecurringWorkflowConflictError("Step completion ownership is invalid")
            row.report_json = report.model_dump(mode="json")

    @staticmethod
    def _report(row: ScheduledStepAttemptRow) -> ScheduledStepReport:
        report = ScheduledStepReport.model_validate(row.report_json)
        if str(report.grant_id) != row.grant_id or report.occurrence_id != row.occurrence_id:
            raise RecurringWorkflowConflictError("Stored step report scope is invalid")
        return report

    def reports(self, profile_id: UUID) -> list[ScheduledStepReport]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(ScheduledStepAttemptRow)
                .join(
                    ScheduledStepGrantRow,
                    ScheduledStepGrantRow.id == ScheduledStepAttemptRow.grant_id,
                )
                .where(ScheduledStepGrantRow.profile_id == str(profile_id))
                .order_by(ScheduledStepAttemptRow.grant_id)
                .limit(100)
            ).all()
            return [self._report(row) for row in rows]

    def list_grants(self, profile_id: UUID) -> list[ScheduledStepGrant]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(ScheduledStepGrantRow)
                .where(ScheduledStepGrantRow.profile_id == str(profile_id))
                .order_by(ScheduledStepGrantRow.id)
                .limit(100)
            ).all()
            return [self._grant(row) for row in rows]

    def context_scope(self, application_id: str) -> tuple[UUID, str]:
        with self._session_factory() as session:
            application = session.get(ApplicationRow, application_id)
            if application is None:
                raise LookupError("Application was not found")
            source = session.get(JobDiscoverySnapshotRow, application.job_id)
            if source is None:
                raise RecurringWorkflowConflictError("Stored job source review is required")
            return UUID(application.profile_id), source.review_fingerprint

    def pending_page(
        self, after_id: str | None = None, *, limit: int = 50
    ) -> list[ScheduledStepGrant]:
        if not 1 <= limit <= 100:
            raise ValueError("Pending page limit must be between one and 100")
        with self._session_factory() as session:
            query = (
                select(ScheduledStepGrantRow)
                .outerjoin(
                    ScheduledStepAttemptRow,
                    ScheduledStepAttemptRow.grant_id == ScheduledStepGrantRow.id,
                )
                .join(
                    CandidateProfileRow, CandidateProfileRow.id == ScheduledStepGrantRow.profile_id
                )
                .where(
                    ScheduledStepGrantRow.revoked.is_(False),
                    ScheduledStepAttemptRow.grant_id.is_(None),
                    CandidateProfileRow.status == "ACTIVE",
                )
            )
            if after_id is not None:
                query = query.where(ScheduledStepGrantRow.id > after_id)
            return [
                self._grant(row)
                for row in session.scalars(
                    query.order_by(ScheduledStepGrantRow.id).limit(limit)
                ).all()
            ]
