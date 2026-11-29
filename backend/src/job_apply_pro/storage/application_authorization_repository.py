"""Encrypted grants and atomic one-effect admission. No browser calls in transactions."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session, object_session

from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorityContext,
    ApplicationAuthorization,
    ApplicationAuthorizationRequest,
    ApplicationNavigationContinuation,
    ApplicationStepPlan,
    ApplicationStepReceipt,
    AuthorizedApplicationAction,
)
from job_apply_pro.domain.recurring_workflows import require_aware
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.storage.application_authorization_context import (
    answer_pin,
    current_source_fingerprint,
    scope_fingerprints,
)
from job_apply_pro.storage.models import (
    ApplicationAnswerRow,
    ApplicationAuthorizationRevisionRow,
    ApplicationAuthorizationRow,
    ApplicationAuthorizationStepRow,
    ApplicationRow,
    BrowserSessionRow,
    CandidateProfileRow,
    DocumentVersionRow,
    JobDiscoverySnapshotRow,
    SupervisedPortalRunRow,
)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class ApplicationAuthorizationConflictError(RuntimeError):
    pass


class ApplicationAuthorizationRepository:
    def __init__(self, sessions: Callable[[], Session], cipher: SensitiveDataCipher) -> None:
        self._sessions, self._cipher = sessions, cipher

    def _grant(self, row: ApplicationAuthorizationRow) -> ApplicationAuthorization:
        value = ApplicationAuthorization.model_validate(
            self._cipher.decrypt_json(
                row.encrypted_payload, context=f"application-authority:{row.id}:v1"
            )
        )
        if (
            value.id,
            value.revision,
            value.status,
            value.context.application_id,
            value.context.profile_id,
            value.context.run_id,
            value.context.browser_session_id,
            value.context.fingerprint,
            value.issued_at,
            value.updated_at,
            value.request.expires_at,
        ) != (
            row.id,
            row.revision,
            row.status,
            row.application_id,
            row.profile_id,
            row.run_id,
            row.browser_session_id,
            row.review_fingerprint,
            _utc(row.created_at),
            _utc(row.updated_at),
            _utc(row.expires_at),
        ):
            raise ApplicationAuthorizationConflictError(
                "Stored application authority is inconsistent"
            )
        return value

    def _receipt(self, row: ApplicationAuthorizationStepRow) -> ApplicationStepReceipt:
        value = ApplicationStepReceipt.model_validate(
            self._cipher.decrypt_json(
                row.encrypted_payload, context=f"application-authority-step:{row.id}:v1"
            )
        )
        if (
            value.id,
            value.authorization_id,
            value.authorization_revision,
            value.sequence,
            value.plan.operation_key,
            value.state,
            value.issued_at,
            value.updated_at,
        ) != (
            row.id,
            row.authorization_id,
            row.authorization_revision,
            row.sequence,
            row.operation_key,
            row.state,
            _utc(row.created_at),
            _utc(row.updated_at),
        ):
            raise ApplicationAuthorizationConflictError("Stored application step is inconsistent")
        session = object_session(row)
        header = (
            session.get(ApplicationAuthorizationRow, value.authorization_id) if session else None
        )
        if header is None:
            raise ApplicationAuthorizationConflictError("Application step authority is missing")
        assert session is not None
        head = self._grant(header)
        grant = self._revision(session, value.authorization_id, value.authorization_revision)
        if (
            row.application_id != grant.context.application_id
            or value.context_fingerprint != grant.effective_context.fingerprint
            or value.authorization_revision > head.revision
            or grant.status != "ACTIVE"
            or (grant.context, grant.request, grant.issued_at)
            != (head.context, head.request, head.issued_at)
            or grant.continuations != head.continuations[: len(grant.continuations)]
        ):
            raise ApplicationAuthorizationConflictError("Application step authority scope changed")
        return value

    def _revision(self, session: Session, grant_id: str, revision: int) -> ApplicationAuthorization:
        row = session.scalar(
            select(ApplicationAuthorizationRevisionRow).where(
                ApplicationAuthorizationRevisionRow.authorization_id == grant_id,
                ApplicationAuthorizationRevisionRow.revision == revision,
            )
        )
        if row is None:
            raise ApplicationAuthorizationConflictError("Historical authority is unavailable")
        value = ApplicationAuthorization.model_validate(
            self._cipher.decrypt_json(
                row.encrypted_payload, context=f"application-authority-revision:{row.id}:v1"
            )
        )
        if (value.id, value.revision, value.status, value.updated_at) != (
            row.authorization_id,
            row.revision,
            row.status,
            _utc(row.created_at),
        ):
            raise ApplicationAuthorizationConflictError("Historical authority changed")
        return value

    def continue_navigation(
        self,
        grant_id: str,
        revision: int,
        continuation: ApplicationNavigationContinuation,
        now: datetime,
    ) -> ApplicationAuthorization:
        """Internal append, only after a trusted service proves the exact native Next."""
        now = require_aware(now)
        with self._sessions() as session, session.begin():
            row = self._lock(session, grant_id, revision)
            grant = self._grant(row)
            receipt_row = session.get(ApplicationAuthorizationStepRow, continuation.receipt_id)
            if receipt_row is None:
                raise ApplicationAuthorizationConflictError("Navigation receipt is missing")
            receipt = self._receipt(receipt_row)
            steps = list(
                session.scalars(
                    select(ApplicationAuthorizationStepRow)
                    .where(ApplicationAuthorizationStepRow.authorization_id == grant_id)
                    .order_by(ApplicationAuthorizationStepRow.sequence)
                )
            )
            if (
                receipt.authorization_id != grant.id
                or receipt.authorization_revision != revision
                or receipt.state != "VERIFIED"
                or receipt.plan.action is not AuthorizedApplicationAction.NAVIGATE
                or receipt.plan.page_fingerprint != continuation.from_page_fingerprint
                or continuation.prior_revision != revision
                or continuation.from_context_fingerprint != receipt.context_fingerprint
                or not steps
                or steps[-1].id != receipt.id
                or any(s.state in {"ADMITTED", "DISPATCHING", "UNCERTAIN"} for s in steps)
                or now < receipt.updated_at
                or not grant.issued_at <= now < grant.request.expires_at
                or (now - _utc(steps[0].created_at)).total_seconds() > grant.request.max_run_seconds
            ):
                raise ApplicationAuthorizationConflictError(
                    "Exact completed navigation is required"
                )
            value = ApplicationAuthorization.model_validate(
                grant.model_dump()
                | {
                    "revision": revision + 1,
                    "updated_at": now,
                    "continuations": (*grant.continuations, continuation),
                }
            )
            self._scope(session, value.effective_context)
            row.revision, row.updated_at = value.revision, now
            row.encrypted_payload = self._cipher.encrypt_json(
                value.model_dump(mode="json"), context=f"application-authority:{value.id}:v1"
            )
            self._save_revision(session, value)
            return value

    def _scope(self, session: Session, context: ApplicationAuthorityContext) -> None:
        candidate = session.get(CandidateProfileRow, context.profile_id)
        application = session.get(ApplicationRow, context.application_id)
        run = session.get(SupervisedPortalRunRow, context.run_id)
        browser = session.get(BrowserSessionRow, context.browser_session_id)
        source = session.get(JobDiscoverySnapshotRow, context.job_id)
        if (
            candidate is None
            or candidate.status not in {"DRAFT", "ACTIVE"}
            or application is None
            or (application.profile_id, application.workflow_id, application.job_id)
            != (context.profile_id, context.workflow_id, context.job_id)
        ):
            raise ApplicationAuthorizationConflictError(
                "Application candidate or job scope changed"
            )
        if (
            run is None
            or (run.workflow_id, run.browser_session_id, run.portal)
            != (context.workflow_id, context.browser_session_id, context.portal)
            or run.state in {"STOPPED", "SUBMISSION_CONFIRMED", "SUBMISSION_UNCERTAIN"}
        ):
            raise ApplicationAuthorizationConflictError("Application run scope changed")
        if (
            browser is None
            or (browser.workflow_id, browser.profile_name, browser.engine)
            != (context.workflow_id, context.profile_name, context.engine)
            or set(browser.allowed_origins_json) != {context.origin}
            or browser.state not in {"ACTIVE", "USER_TAKEOVER"}
        ):
            raise ApplicationAuthorizationConflictError("Browser account scope changed")
        observation = browser.last_observation_json or {}
        authority = observation.get("authority_context")
        if (
            not isinstance(authority, dict)
            or authority.get("browser_context_id") != context.browser_context_id
            or authority.get("account_context_fingerprint") != context.account_context_fingerprint
            or authority.get("current_url_fingerprint") != context.current_url_fingerprint
        ):
            raise ApplicationAuthorizationConflictError(
                "Captured browser authority context changed"
            )
        if application.selected_document_version_id != context.document_version_id:
            raise ApplicationAuthorizationConflictError("Selected resume changed")
        if context.document_version_id:
            version = session.get(DocumentVersionRow, context.document_version_id)
            if version is None or version.sha256 != context.document_sha256:
                raise ApplicationAuthorizationConflictError("Immutable resume content changed")
        try:
            source_matches = (
                source is not None
                and current_source_fingerprint(session, self._cipher, context.job_id)
                == context.source_fingerprint
            )
        except ValueError as error:
            raise ApplicationAuthorizationConflictError("Saved job source changed") from error
        if not source_matches:
            raise ApplicationAuthorizationConflictError("Saved job source changed")
        for pin in context.answers:
            answer = session.get(ApplicationAnswerRow, pin.answer_id)
            if (
                answer is None
                or (
                    answer.application_id,
                    answer.profile_id,
                    answer.job_id,
                    answer.revision,
                    answer.canonical_field,
                )
                != (
                    context.application_id,
                    context.profile_id,
                    context.job_id,
                    pin.revision,
                    pin.canonical_field,
                )
                or answer.status not in {"REVIEWED", "PROMOTED"}
                or answer.reuse_permission not in {"APPLICATIONS", "ANY"}
            ):
                raise ApplicationAuthorizationConflictError(
                    "An authorized answer is no longer current and reviewed"
                )
            if answer_pin(answer, self._cipher) != pin:
                raise ApplicationAuthorizationConflictError("Reviewed answer content changed")
        try:
            actual = scope_fingerprints(
                session,
                context.profile_id,
                context.application_id,
                context.job_id,
                context.answers,
                context.document_version_id,
            )
        except ValueError as error:
            raise ApplicationAuthorizationConflictError(str(error)) from None
        if actual != (context.readiness_fingerprint, context.evidence_fingerprint):
            raise ApplicationAuthorizationConflictError("Readiness or candidate evidence changed")

    def _save_revision(self, session: Session, grant: ApplicationAuthorization) -> None:
        revision_id = str(uuid4())
        session.add(
            ApplicationAuthorizationRevisionRow(
                id=revision_id,
                authorization_id=grant.id,
                revision=grant.revision,
                status=grant.status,
                encrypted_payload=self._cipher.encrypt_json(
                    grant.model_dump(mode="json"),
                    context=f"application-authority-revision:{revision_id}:v1",
                ),
                created_at=grant.updated_at,
            )
        )

    def create(
        self,
        context: ApplicationAuthorityContext,
        request: ApplicationAuthorizationRequest,
        now: datetime,
    ) -> ApplicationAuthorization:
        now = require_aware(now)
        grant = ApplicationAuthorization(
            id=str(uuid4()),
            revision=1,
            status="ACTIVE",
            context=context,
            request=request,
            issued_at=now,
            updated_at=now,
        )
        with self._sessions() as session, session.begin():
            self._scope(session, context)
            session.add(
                ApplicationAuthorizationRow(
                    id=grant.id,
                    application_id=context.application_id,
                    profile_id=context.profile_id,
                    run_id=context.run_id,
                    browser_session_id=context.browser_session_id,
                    revision=1,
                    status=grant.status,
                    review_fingerprint=context.fingerprint,
                    encrypted_payload=self._cipher.encrypt_json(
                        grant.model_dump(mode="json"),
                        context=f"application-authority:{grant.id}:v1",
                    ),
                    created_at=now,
                    updated_at=now,
                    expires_at=request.expires_at,
                )
            )
            session.flush()
            self._save_revision(session, grant)
        return grant

    def get(self, grant_id: str) -> ApplicationAuthorization:
        with self._sessions() as session:
            row = session.get(ApplicationAuthorizationRow, grant_id)
            if row is None:
                raise LookupError("Application authority was not found")
            return self._grant(row)

    def list_steps(self, grant_id: str) -> list[ApplicationStepReceipt]:
        with self._sessions() as session:
            return [
                self._receipt(row)
                for row in session.scalars(
                    select(ApplicationAuthorizationStepRow)
                    .where(ApplicationAuthorizationStepRow.authorization_id == grant_id)
                    .order_by(ApplicationAuthorizationStepRow.sequence)
                )
            ]

    def _lock(self, session: Session, grant_id: str, revision: int) -> ApplicationAuthorizationRow:
        updated = session.connection().execute(
            update(ApplicationAuthorizationRow)
            .where(
                ApplicationAuthorizationRow.id == grant_id,
                ApplicationAuthorizationRow.revision == revision,
                ApplicationAuthorizationRow.status == "ACTIVE",
            )
            .values(updated_at=ApplicationAuthorizationRow.updated_at)
        )
        if updated.rowcount != 1:
            raise ApplicationAuthorizationConflictError(
                "Application authority changed or was revoked"
            )
        session.expire_all()
        row = session.get(ApplicationAuthorizationRow, grant_id)
        assert row is not None
        return row

    def retire(
        self, grant_id: str, revision: int, status: Literal["REVOKED", "COMPLETED"], now: datetime
    ) -> ApplicationAuthorization:
        now = require_aware(now)
        with self._sessions() as session, session.begin():
            row = self._lock(session, grant_id, revision)
            grant = ApplicationAuthorization.model_validate(
                self._grant(row).model_dump()
                | {"revision": revision + 1, "status": status, "updated_at": now}
            )
            row.revision, row.status, row.updated_at = grant.revision, status, now
            row.encrypted_payload = self._cipher.encrypt_json(
                grant.model_dump(mode="json"), context=f"application-authority:{grant.id}:v1"
            )
            self._save_revision(session, grant)
            return grant

    def admit(
        self,
        grant_id: str,
        revision: int,
        context: ApplicationAuthorityContext,
        plan: ApplicationStepPlan,
        now: datetime,
    ) -> ApplicationStepReceipt:
        now = require_aware(now)
        with self._sessions() as session, session.begin():
            grant = self._grant(self._lock(session, grant_id, revision))
            self._validate_current(session, grant, context, now)
            steps = [
                self._receipt(row)
                for row in session.scalars(
                    select(ApplicationAuthorizationStepRow)
                    .where(ApplicationAuthorizationStepRow.authorization_id == grant_id)
                    .order_by(ApplicationAuthorizationStepRow.sequence)
                )
            ]
            application_steps = [
                self._receipt(row)
                for row in session.scalars(
                    select(ApplicationAuthorizationStepRow).where(
                        ApplicationAuthorizationStepRow.application_id == context.application_id
                    )
                )
            ]
            if any(s.state in {"ADMITTED", "DISPATCHING", "UNCERTAIN"} for s in application_steps):
                raise ApplicationAuthorizationConflictError(
                    "An admitted or uncertain application operation needs reconciliation"
                )
            if any(s.plan.operation_key == plan.operation_key for s in application_steps):
                raise ApplicationAuthorizationConflictError(
                    "This application control was already attempted"
                )
            continued = {item.receipt_id for item in grant.continuations}
            if any(
                step.state == "VERIFIED"
                and step.plan.action is AuthorizedApplicationAction.NAVIGATE
                and step.id not in continued
                for step in steps
            ):
                raise ApplicationAuthorizationConflictError(
                    "A verified Next requires its exact derived continuation before another effect"
                )
            if len(steps) >= grant.request.max_steps:
                raise ApplicationAuthorizationConflictError("Application step budget exhausted")
            if any(s.state in {"ADMITTED", "DISPATCHING", "UNCERTAIN"} for s in steps):
                raise ApplicationAuthorizationConflictError(
                    "An admitted or uncertain operation needs reconciliation"
                )
            if any(s.plan.operation_key == plan.operation_key for s in steps):
                raise ApplicationAuthorizationConflictError(
                    "This control was already attempted on this page"
                )
            if steps and (now - steps[0].issued_at).total_seconds() > grant.request.max_run_seconds:
                raise ApplicationAuthorizationConflictError(
                    "Application execution time budget exhausted"
                )
            if (
                plan.action is AuthorizedApplicationAction.NAVIGATE
                and sum(s.plan.action is AuthorizedApplicationAction.NAVIGATE for s in steps)
                >= grant.request.max_navigation_steps
            ):
                raise ApplicationAuthorizationConflictError(
                    "Application navigation budget exhausted"
                )
            if plan.action is AuthorizedApplicationAction.FIELD:
                pins = [
                    a
                    for a in context.answers
                    if (a.answer_id, a.revision, a.content_fingerprint)
                    == (plan.answer_id, plan.answer_revision, plan.answer_fingerprint)
                ]
                if len(pins) != 1:
                    raise ApplicationAuthorizationConflictError(
                        "Field is not bound to an authorized current answer"
                    )
            if plan.action is AuthorizedApplicationAction.DOCUMENT_UPLOAD and (
                plan.document_version_id,
                plan.document_sha256,
            ) != (context.document_version_id, context.document_sha256):
                raise ApplicationAuthorizationConflictError(
                    "Upload is not the authorized immutable document"
                )
            receipt = ApplicationStepReceipt(
                id=str(uuid4()),
                authorization_id=grant_id,
                authorization_revision=revision,
                sequence=len(steps) + 1,
                plan=plan,
                context_fingerprint=context.fingerprint,
                state="ADMITTED",
                issued_at=now,
                updated_at=now,
            )
            session.add(
                ApplicationAuthorizationStepRow(
                    id=receipt.id,
                    authorization_id=grant_id,
                    application_id=context.application_id,
                    authorization_revision=revision,
                    sequence=receipt.sequence,
                    operation_key=plan.operation_key,
                    state=receipt.state,
                    encrypted_payload=self._cipher.encrypt_json(
                        receipt.model_dump(mode="json"),
                        context=f"application-authority-step:{receipt.id}:v1",
                    ),
                    created_at=now,
                    updated_at=now,
                )
            )
            return receipt

    def _validate_current(
        self,
        session: Session,
        grant: ApplicationAuthorization,
        context: ApplicationAuthorityContext,
        now: datetime,
    ) -> None:
        session.connection().execute(
            update(ApplicationRow)
            .where(ApplicationRow.id == context.application_id)
            .values(updated_at=ApplicationRow.updated_at)
        )
        if context.fingerprint != grant.effective_context.fingerprint:
            raise ApplicationAuthorizationConflictError(
                "Candidate, account, evidence, document or destination changed"
            )
        if now >= grant.request.expires_at or now < grant.issued_at:
            raise ApplicationAuthorizationConflictError(
                "Application authority expired or clock moved backwards"
            )
        self._scope(session, context)

    def claim(
        self, step_id: str, context: ApplicationAuthorityContext, now: datetime
    ) -> ApplicationStepReceipt:
        now = require_aware(now)
        with self._sessions() as session, session.begin():
            row = session.get(ApplicationAuthorizationStepRow, step_id)
            if row is None:
                raise LookupError("Application step was not found")
            receipt = self._receipt(row)
            grant = self._grant(
                self._lock(session, receipt.authorization_id, receipt.authorization_revision)
            )
            self._validate_current(session, grant, context, now)
            row = session.get(ApplicationAuthorizationStepRow, step_id)
            assert row is not None
            receipt = self._receipt(row)
            if receipt.state != "ADMITTED" or receipt.context_fingerprint != context.fingerprint:
                raise ApplicationAuthorizationConflictError(
                    "Application step was already claimed or changed"
                )
            return self._transition(row, receipt, "DISPATCHING", now)

    def finish(
        self,
        step_id: str,
        state: Literal["VERIFIED", "BLOCKED", "UNCERTAIN"],
        now: datetime,
        result_fingerprint: str | None = None,
    ) -> ApplicationStepReceipt:
        now = require_aware(now)
        with self._sessions() as session, session.begin():
            updated = session.connection().execute(
                update(ApplicationAuthorizationStepRow)
                .where(
                    ApplicationAuthorizationStepRow.id == step_id,
                    ApplicationAuthorizationStepRow.state == "DISPATCHING",
                )
                .values(updated_at=ApplicationAuthorizationStepRow.updated_at)
            )
            if updated.rowcount != 1:
                raise ApplicationAuthorizationConflictError(
                    "Only the single claimed operation can record its outcome"
                )
            row = session.get(ApplicationAuthorizationStepRow, step_id)
            assert row is not None
            return self._transition(row, self._receipt(row), state, now, result_fingerprint)

    def _transition(
        self,
        row: ApplicationAuthorizationStepRow,
        receipt: ApplicationStepReceipt,
        state: str,
        now: datetime,
        result_fingerprint: str | None = None,
    ) -> ApplicationStepReceipt:
        value = ApplicationStepReceipt.model_validate(
            receipt.model_dump()
            | {"state": state, "updated_at": now, "result_fingerprint": result_fingerprint}
        )
        row.state, row.updated_at = value.state, now
        row.encrypted_payload = self._cipher.encrypt_json(
            value.model_dump(mode="json"), context=f"application-authority-step:{value.id}:v1"
        )
        return value

    def require_current(
        self, grant_id: str, revision: int, now: datetime
    ) -> ApplicationAuthorization:
        """Read-only revalidation for an internal runtime operation authority."""
        now = require_aware(now)
        with self._sessions() as session:
            row = session.get(ApplicationAuthorizationRow, grant_id)
            if row is None:
                raise LookupError("Application authority was not found")
            grant = self._grant(row)
            if (
                grant.status != "ACTIVE"
                or grant.revision != revision
                or not grant.issued_at <= now < grant.request.expires_at
            ):
                raise ApplicationAuthorizationConflictError(
                    "Application authority expired or changed"
                )
            self._scope(session, grant.effective_context)
            return grant

    def get_step(self, step_id: str) -> ApplicationStepReceipt:
        with self._sessions() as session:
            row = session.get(ApplicationAuthorizationStepRow, step_id)
            if row is None:
                raise LookupError("Application operation was not found")
            return self._receipt(row)

    def list_for_application(self, application_id: str) -> list[ApplicationAuthorization]:
        with self._sessions() as session:
            return [
                self._grant(row)
                for row in session.scalars(
                    select(ApplicationAuthorizationRow)
                    .where(ApplicationAuthorizationRow.application_id == application_id)
                    .order_by(ApplicationAuthorizationRow.created_at.desc())
                )
            ]
