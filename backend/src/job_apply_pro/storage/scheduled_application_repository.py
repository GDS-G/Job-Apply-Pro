"""Atomic occurrence, canonical-job budget and one-use application continuation grants."""

import hashlib
import json
import secrets
from collections.abc import Callable
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from job_apply_pro.domain.application_authorization import authority_fingerprint
from job_apply_pro.domain.recurring_configuration import ScheduleConfiguration
from job_apply_pro.domain.recurring_workflows import (
    DailyWorkflowSchedule,
    ProfileDispatchBudget,
    latest_due_occurrence,
    require_aware,
)
from job_apply_pro.domain.scheduled_applications import (
    ScheduledApplicationGrant,
    ScheduledApplicationPreview,
    ScheduledApplicationPreviewRequest,
    next_application_occurrence,
)
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.services.application_coordinator import ApplicationRunReport
from job_apply_pro.storage.application_authorization_repository import (
    ApplicationAuthorizationRepository,
    _utc,
)
from job_apply_pro.storage.models import (
    ApplicationAuthorizationRow,
    ApplicationAuthorizationStepRow,
    CandidateProfileRow,
    JobRow,
    RecurringWorkflowBudgetRow,
    RecurringWorkflowOccurrenceRow,
    RecurringWorkflowReservationRow,
    RecurringWorkflowScheduleRow,
)
from job_apply_pro.storage.recurring_workflow_repository import (
    RecurringWorkflowConflictError,
    RecurringWorkflowRepository,
)
from job_apply_pro.storage.scheduled_application_models import ScheduledApplicationGrantRow

RUNTIME_EPOCH = secrets.token_urlsafe(32)


class ScheduledApplicationRepository(RecurringWorkflowRepository):
    def __init__(
        self,
        sessions: Callable[[], Session],
        cipher: SensitiveDataCipher,
        *,
        runtime_epoch: str = RUNTIME_EPOCH,
    ) -> None:
        super().__init__(sessions)
        self.cipher, self.runtime_epoch = cipher, runtime_epoch
        self.authorities = ApplicationAuthorizationRepository(sessions, cipher)

    def _grant(self, row: ScheduledApplicationGrantRow) -> ScheduledApplicationGrant:
        value = ScheduledApplicationGrant.model_validate(
            self.cipher.decrypt_json(
                row.encrypted_payload, context=f"scheduled-application:{row.id}:v1"
            )
        )
        p = value.preview
        if (
            str(value.id),
            str(p.profile_id),
            p.application_id,
            p.authorization.id,
            str(p.schedule.policy.id),
            p.occurrence.id,
            value.revision,
            value.state,
            p.runtime_epoch,
            value.issued_at,
            value.updated_at,
            str(value.admission_id) if value.admission_id else None,
        ) != (
            row.id,
            row.profile_id,
            row.application_id,
            row.authorization_id,
            row.schedule_id,
            row.occurrence_id,
            row.revision,
            row.state,
            row.runtime_epoch,
            _utc(row.created_at),
            _utc(row.updated_at),
            row.owner_token,
        ):
            raise RecurringWorkflowConflictError("Scheduled application history changed")
        if (value.state == "PENDING" and row.owner_token is not None) or (
            (value.state == "ADMITTED" or value.report is not None) and row.owner_token is None
        ):
            raise RecurringWorkflowConflictError("Scheduled admission ownership changed")
        return value

    def _save(self, row: ScheduledApplicationGrantRow, value: ScheduledApplicationGrant) -> None:
        row.revision, row.state, row.updated_at = value.revision, value.state, value.updated_at
        row.encrypted_payload = self.cipher.encrypt_json(
            value.model_dump(mode="json"), context=f"scheduled-application:{value.id}:v1"
        )

    def _configuration(self, session: Session, preview: ScheduledApplicationPreview) -> None:
        schedule = session.get(RecurringWorkflowScheduleRow, str(preview.schedule.policy.id))
        budget = session.get(RecurringWorkflowBudgetRow, str(preview.profile_id))
        candidate = session.get(CandidateProfileRow, str(preview.profile_id))
        if (
            candidate is None
            or candidate.status != "ACTIVE"
            or schedule is None
            or schedule.profile_id != str(preview.profile_id)
            or schedule.revision != preview.schedule.revision
            or DailyWorkflowSchedule.model_validate(schedule.policy_json) != preview.schedule.policy
            or not preview.schedule.policy.enabled
            or budget is None
            or budget.revision != preview.budget.revision
            or budget.daily_cap != preview.budget.max_dispatches_per_utc_day
            or budget.daily_cap == 0
            or preview.runtime_epoch != self.runtime_epoch
        ):
            raise RecurringWorkflowConflictError("Schedule, candidate, budget or runtime changed")

    def _snapshot(
        self,
        session: Session,
        profile_id: UUID,
        application_id: str,
        request: ScheduledApplicationPreviewRequest,
        now: datetime,
    ) -> ScheduledApplicationPreview:
        schedule = session.get(RecurringWorkflowScheduleRow, str(request.schedule_id))
        budget = session.get(RecurringWorkflowBudgetRow, str(profile_id))
        header = session.get(ApplicationAuthorizationRow, request.authorization_id)
        if schedule is None or budget is None or header is None:
            raise LookupError("Schedule, budget or application authority is missing")
        authority = self.authorities._grant(header)
        if (
            authority.context.application_id != application_id
            or authority.context.profile_id != str(profile_id)
            or authority.status != "ACTIVE"
            or authority.revision != request.expected_authorization_revision
        ):
            raise RecurringWorkflowConflictError("Exact existing application authority changed")
        policy = DailyWorkflowSchedule.model_validate(schedule.policy_json)
        steps = [
            self.authorities._receipt(row)
            for row in session.scalars(
                select(ApplicationAuthorizationStepRow)
                .where(ApplicationAuthorizationStepRow.application_id == application_id)
                .order_by(ApplicationAuthorizationStepRow.id)
            )
        ]
        if any(step.state != "VERIFIED" for step in steps):
            raise RecurringWorkflowConflictError("An application operation requires reconciliation")
        job = session.get(JobRow, authority.context.job_id)
        if job is None:
            raise RecurringWorkflowConflictError("Canonical job identity is missing")
        canonical = hashlib.sha256(
            json.dumps([job.source, job.external_id], separators=(",", ":")).encode()
        ).hexdigest()
        preview = ScheduledApplicationPreview(
            profile_id=profile_id,
            application_id=application_id,
            schedule=ScheduleConfiguration(policy=policy, revision=schedule.revision),
            budget=ProfileDispatchBudget(
                profile_id=profile_id,
                revision=budget.revision,
                max_dispatches_per_utc_day=budget.daily_cap,
            ),
            occurrence=next_application_occurrence(policy, now),
            authorization=authority,
            steps_fingerprint=authority_fingerprint(
                {"steps": [s.model_dump(mode="json") for s in steps]}
            ),
            runtime_epoch=self.runtime_epoch,
            canonical_identity=canonical,
        )
        self._configuration(session, preview)
        self.authorities._validate_current(session, authority, authority.effective_context, now)
        return preview

    def preview(
        self,
        profile_id: UUID,
        application_id: str,
        request: ScheduledApplicationPreviewRequest,
        now: datetime,
    ) -> ScheduledApplicationPreview:
        now = require_aware(now)
        with self._transaction() as session:
            return self._snapshot(session, profile_id, application_id, request, now)

    def issue(
        self, preview: ScheduledApplicationPreview, now: datetime
    ) -> ScheduledApplicationGrant:
        now = require_aware(now)
        with self._transaction() as session:
            current = self._snapshot(
                session,
                preview.profile_id,
                preview.application_id,
                ScheduledApplicationPreviewRequest(
                    schedule_id=preview.schedule.policy.id,
                    authorization_id=preview.authorization.id,
                    expected_authorization_revision=preview.authorization.revision,
                ),
                now,
            )
            if current != preview:
                raise RecurringWorkflowConflictError("Scheduled application review changed")
            if (
                session.scalar(
                    select(ScheduledApplicationGrantRow.id).where(
                        ScheduledApplicationGrantRow.authorization_id == preview.authorization.id,
                        ScheduledApplicationGrantRow.state.in_(["PENDING", "ADMITTED"]),
                    )
                )
                is not None
            ):
                raise RecurringWorkflowConflictError(
                    "This authority is already scheduled or admitted"
                )
            value = ScheduledApplicationGrant(
                id=uuid4(),
                revision=1,
                state="PENDING",
                preview=preview,
                issued_at=now,
                updated_at=now,
            )
            row = ScheduledApplicationGrantRow(
                id=str(value.id),
                profile_id=str(preview.profile_id),
                application_id=preview.application_id,
                authorization_id=preview.authorization.id,
                schedule_id=str(preview.schedule.policy.id),
                occurrence_id=preview.occurrence.id,
                runtime_epoch=self.runtime_epoch,
                owner_token=None,
                created_at=now,
            )
            self._save(row, value)
            session.add(row)
            return value

    def get(
        self, profile_id: UUID, application_id: str, grant_id: UUID
    ) -> ScheduledApplicationGrant:
        with self._session_factory() as session:
            return self._grant(self._owned(session, profile_id, application_id, grant_id))

    @staticmethod
    def _owned(
        session: Session, profile_id: UUID, application_id: str, grant_id: UUID
    ) -> ScheduledApplicationGrantRow:
        row = session.get(ScheduledApplicationGrantRow, str(grant_id))
        if row is None or (row.profile_id, row.application_id) != (str(profile_id), application_id):
            raise LookupError("Scheduled application grant was not found")
        return row

    def list_for_application(
        self, profile_id: UUID, application_id: str
    ) -> list[ScheduledApplicationGrant]:
        with self._session_factory() as session:
            return [
                self._grant(row)
                for row in session.scalars(
                    select(ScheduledApplicationGrantRow)
                    .where(
                        ScheduledApplicationGrantRow.profile_id == str(profile_id),
                        ScheduledApplicationGrantRow.application_id == application_id,
                    )
                    .order_by(ScheduledApplicationGrantRow.created_at.desc())
                    .limit(100)
                )
            ]

    def pending_page(
        self, after_id: str | None = None, *, limit: int = 50
    ) -> list[ScheduledApplicationGrant]:
        if not 1 <= limit <= 100:
            raise ValueError("Pending grant limit is outside supported bounds")
        with self._session_factory() as session:
            query = select(ScheduledApplicationGrantRow).where(
                ScheduledApplicationGrantRow.state == "PENDING",
                ScheduledApplicationGrantRow.runtime_epoch == self.runtime_epoch,
            )
            if after_id is not None:
                query = query.where(ScheduledApplicationGrantRow.id > after_id)
            return [
                self._grant(row)
                for row in session.scalars(
                    query.order_by(ScheduledApplicationGrantRow.id).limit(limit)
                )
            ]

    def revoke(
        self, profile_id: UUID, application_id: str, grant_id: UUID, revision: int, now: datetime
    ) -> ScheduledApplicationGrant:
        with self._transaction() as session:
            row = self._owned(session, profile_id, application_id, grant_id)
            value = self._grant(row)
            if value.revision != revision or value.state not in {"PENDING", "ADMITTED"}:
                raise RecurringWorkflowConflictError("Scheduled grant already changed")
            updated = ScheduledApplicationGrant.model_validate(
                value.model_dump()
                | {
                    "revision": revision + 1,
                    "state": "REVOKED",
                    "updated_at": require_aware(now),
                    "reason": "USER_REVOKED",
                }
            )
            self._save(row, updated)
            return updated

    def block_pending(self, grant: ScheduledApplicationGrant, now: datetime) -> None:
        with self._transaction() as session:
            row = self._owned(
                session, grant.preview.profile_id, grant.preview.application_id, grant.id
            )
            value = self._grant(row)
            if value.revision != grant.revision or value.state != "PENDING":
                raise RecurringWorkflowConflictError("Scheduled grant already changed")
            self._save(
                row,
                ScheduledApplicationGrant.model_validate(
                    value.model_dump()
                    | {
                        "revision": value.revision + 1,
                        "state": "BLOCKED",
                        "updated_at": require_aware(now),
                        "reason": "SCHEDULE_OR_APPLICATION_REVIEW_CHANGED",
                    }
                ),
            )

    def admit(
        self, grant: ScheduledApplicationGrant, now: datetime
    ) -> tuple[ScheduledApplicationGrant, str]:
        now = require_aware(now)
        preview = grant.preview
        with self._transaction() as session:
            row = self._owned(session, preview.profile_id, preview.application_id, grant.id)
            stored = self._grant(row)
            if stored != grant or stored.state != "PENDING":
                raise RecurringWorkflowConflictError(
                    "Scheduled grant was already consumed or changed"
                )
            current = self._snapshot(
                session,
                preview.profile_id,
                preview.application_id,
                ScheduledApplicationPreviewRequest(
                    schedule_id=preview.schedule.policy.id,
                    authorization_id=preview.authorization.id,
                    expected_authorization_revision=preview.authorization.revision,
                ),
                now,
            )
            if (
                current != preview
                or latest_due_occurrence(preview.schedule.policy, now) != preview.occurrence
            ):
                raise RecurringWorkflowConflictError(
                    "Exact reviewed occurrence is not due or changed"
                )
            canonical = preview.canonical_identity
            if (
                session.scalar(
                    select(RecurringWorkflowReservationRow.id).where(
                        RecurringWorkflowReservationRow.profile_id == str(preview.profile_id),
                        RecurringWorkflowReservationRow.canonical_identity == canonical,
                    )
                )
                is not None
            ):
                raise RecurringWorkflowConflictError("Canonical job already has a reserved attempt")
            daily = (
                session.scalar(
                    select(func.count())
                    .select_from(RecurringWorkflowReservationRow)
                    .where(
                        RecurringWorkflowReservationRow.profile_id == str(preview.profile_id),
                        RecurringWorkflowReservationRow.budget_day == now.date(),
                    )
                )
                or 0
            )
            run_count = (
                session.scalar(
                    select(func.count())
                    .select_from(RecurringWorkflowReservationRow)
                    .where(
                        RecurringWorkflowReservationRow.occurrence_id == preview.occurrence.id,
                    )
                )
                or 0
            )
            if (
                daily >= preview.budget.max_dispatches_per_utc_day
                or run_count >= preview.schedule.policy.max_jobs_per_run
            ):
                raise RecurringWorkflowConflictError("Daily or occurrence dispatch cap reached")
            occurrence = session.get(RecurringWorkflowOccurrenceRow, preview.occurrence.id)
            if occurrence is None:
                session.add(
                    RecurringWorkflowOccurrenceRow(
                        id=preview.occurrence.id,
                        schedule_id=str(preview.schedule.policy.id),
                        profile_id=str(preview.profile_id),
                        local_date=preview.occurrence.local_date,
                        schedule_revision=preview.schedule.revision,
                        owner_token=str(uuid4()),
                        occurrence_json=preview.occurrence.model_dump(mode="json"),
                        summary_json=None,
                    )
                )
                session.flush()
            elif (
                self._stored_occurrence(occurrence) != preview.occurrence
                or occurrence.schedule_revision != preview.schedule.revision
                or occurrence.summary_json is not None
            ):
                raise RecurringWorkflowConflictError("Occurrence is closed or changed")
            session.add(
                RecurringWorkflowReservationRow(
                    id=str(uuid4()),
                    occurrence_id=preview.occurrence.id,
                    profile_id=str(preview.profile_id),
                    canonical_identity=canonical,
                    budget_day=now.date(),
                    reserved_at=now,
                )
            )
            owner = uuid4()
            admitted = ScheduledApplicationGrant.model_validate(
                stored.model_dump()
                | {
                    "revision": stored.revision + 1,
                    "state": "ADMITTED",
                    "updated_at": now,
                    "admission_id": owner,
                }
            )
            row.owner_token = str(owner)
            self._save(row, admitted)
            return admitted, str(owner)

    def require_running(self, grant: ScheduledApplicationGrant, owner: str, now: datetime) -> None:
        now = require_aware(now)
        with self._session_factory() as session:
            row = self._owned(
                session, grant.preview.profile_id, grant.preview.application_id, grant.id
            )
            current = self._grant(row)
            self._configuration(session, current.preview)
            if (
                current.state != "ADMITTED"
                or row.owner_token != owner
                or current.preview != grant.preview
                or now < current.updated_at
                or now >= current.preview.authorization.request.expires_at
            ):
                raise RecurringWorkflowConflictError(
                    "Scheduled continuation was stopped or expired"
                )

    def complete(
        self,
        grant: ScheduledApplicationGrant,
        owner: str,
        report: ApplicationRunReport,
        now: datetime,
    ) -> ScheduledApplicationGrant:
        with self._transaction() as session:
            row = self._owned(
                session, grant.preview.profile_id, grant.preview.application_id, grant.id
            )
            current = self._grant(row)
            if (
                row.owner_token != owner
                or current.state not in {"ADMITTED", "REVOKED"}
                or current.preview != grant.preview
                or current.report is not None
            ):
                raise RecurringWorkflowConflictError("Scheduled completion ownership changed")
            updated = ScheduledApplicationGrant.model_validate(
                current.model_dump()
                | {
                    "revision": current.revision + 1,
                    "state": "REVOKED" if current.state == "REVOKED" else report.status,
                    "report": report,
                    "reason": report.reason,
                    "updated_at": require_aware(now),
                }
            )
            self._save(row, updated)
            return updated
