"""Encrypted handoff history and atomic guard-before-launch persistence."""

from datetime import UTC, datetime
from typing import Any, cast
from urllib.parse import urlsplit
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from job_apply_pro.domain.browser import BrowserSessionRecord
from job_apply_pro.domain.employer_handoff import (
    EmployerDestinationBinding,
    EmployerHandoffAdmission,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.storage.models import (
    ApplicationRow,
    BrowserSessionRow,
    EmployerDestinationBindingRevisionRow,
    EmployerDestinationBindingRow,
    EmployerHandoffAdmissionRow,
    EmployerTargetSessionRow,
    JobRow,
    SupervisedPortalRunRow,
)


class EmployerHandoffConflictError(ValueError):
    pass


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _origin(url: str) -> str:
    parsed = urlsplit(url)
    if not parsed.hostname or parsed.scheme not in {"http", "https"}:
        return ""
    host = parsed.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    return f"{parsed.scheme}://{host}" + (f":{parsed.port}" if parsed.port else "")


class EmployerHandoffRepository:
    def __init__(self, session: Session, cipher: SensitiveDataCipher) -> None:
        self._session = session
        self._cipher = cipher

    def list_admissions(self, application_id: str) -> list[EmployerHandoffAdmission]:
        ids = self._session.scalars(
            select(EmployerHandoffAdmissionRow.id)
            .where(EmployerHandoffAdmissionRow.application_id == application_id)
            .order_by(EmployerHandoffAdmissionRow.created_at.desc(), EmployerHandoffAdmissionRow.id)
        ).all()
        values = [self.admission(admission_id) for admission_id in ids]
        if any(value.context.application_id != application_id for value in values):
            raise EmployerHandoffConflictError("Employer admission ownership is inconsistent")
        return values

    def list_bindings(self, application_id: str) -> list[EmployerDestinationBinding]:
        ids = self._session.scalars(
            select(EmployerDestinationBindingRow.id)
            .where(EmployerDestinationBindingRow.application_id == application_id)
            .order_by(
                EmployerDestinationBindingRow.updated_at.desc(), EmployerDestinationBindingRow.id
            )
        ).all()
        values = [self.binding(binding_id) for binding_id in ids]
        if any(value.context.application_id != application_id for value in values):
            raise EmployerHandoffConflictError("Employer binding ownership is inconsistent")
        return values

    def add_admission(self, admission: EmployerHandoffAdmission) -> None:
        if admission.state != "PREPARED" or admission.target_session_id is not None:
            raise EmployerHandoffConflictError("New employer admission must be unconsumed")
        self._session.add(
            EmployerHandoffAdmissionRow(
                id=admission.id,
                application_id=admission.context.application_id,
                source_run_id=admission.context.source_run_id,
                source_session_id=admission.context.source_session_id,
                target_session_id=None,
                state=admission.state,
                review_fingerprint=admission.review_fingerprint,
                encrypted_payload=self._cipher.encrypt_json(
                    admission.model_dump(mode="json"),
                    context=f"employer-admission:{admission.id}:v1",
                ),
                created_at=admission.created_at,
                updated_at=admission.updated_at,
                expires_at=admission.expires_at,
            )
        )
        self._session.commit()

    def admission(self, admission_id: str) -> EmployerHandoffAdmission:
        row = self._session.get(EmployerHandoffAdmissionRow, admission_id, populate_existing=True)
        if row is None:
            raise EmployerHandoffConflictError("Employer admission is unavailable")
        value = EmployerHandoffAdmission.model_validate(
            self._cipher.decrypt_json(
                row.encrypted_payload, context=f"employer-admission:{row.id}:v1"
            )
        )
        if (
            value.id != row.id
            or value.context.application_id != row.application_id
            or value.context.source_run_id != row.source_run_id
            or value.context.source_session_id != row.source_session_id
            or value.target_session_id != row.target_session_id
            or value.state != row.state
            or value.review_fingerprint != row.review_fingerprint
            or value.expires_at != _utc(row.expires_at)
        ):
            raise EmployerHandoffConflictError("Employer admission integrity failed")
        return value

    def reserve_target(self, admission_id: str, record: BrowserSessionRecord) -> None:
        """Commit session, immutable private guard and consumption in one transaction."""
        admission = self.admission(admission_id)
        if (
            admission.state != "PREPARED"
            or admission.expires_at <= utc_now()
            or record.workflow_id != admission.context.workflow_id
            or record.profile_name != admission.target_profile_name
            or record.allowed_origins != [admission.target.origin]
            or record.current_url != admission.target.display_url
        ):
            raise EmployerHandoffConflictError("Employer admission is stale or mismatched")
        consumed = admission.model_copy(
            update={"state": "LAUNCHING", "target_session_id": record.id, "updated_at": utc_now()}
        )
        try:
            self._session.add(
                BrowserSessionRow(
                    id=record.id,
                    workflow_id=record.workflow_id,
                    engine=record.engine.value,
                    profile_name=record.profile_name,
                    user_data_dir=record.user_data_dir,
                    artifact_dir=record.artifact_dir,
                    headless=record.headless,
                    state=record.state.value,
                    current_url=record.current_url,
                    allowed_origins_json=record.allowed_origins,
                    last_observation_json=None,
                    trace_path=None,
                    created_at=record.created_at,
                    updated_at=record.updated_at,
                )
            )
            self._session.flush()
            result = self._session.execute(
                update(EmployerHandoffAdmissionRow)
                .where(
                    EmployerHandoffAdmissionRow.id == admission.id,
                    EmployerHandoffAdmissionRow.state == "PREPARED",
                    EmployerHandoffAdmissionRow.review_fingerprint == admission.review_fingerprint,
                )
                .values(
                    state="LAUNCHING",
                    target_session_id=record.id,
                    updated_at=consumed.updated_at,
                    encrypted_payload=self._cipher.encrypt_json(
                        consumed.model_dump(mode="json"),
                        context=f"employer-admission:{admission.id}:v1",
                    ),
                )
            )
            if cast(CursorResult[Any], result).rowcount != 1:
                raise EmployerHandoffConflictError("Employer admission was already consumed")
            self._session.add(
                EmployerTargetSessionRow(
                    session_id=record.id,
                    admission_id=admission.id,
                    private_navigation=True,
                    requires_destination_binding=True,
                    recovery_policy="fresh_admission_required",
                    created_at=record.created_at,
                )
            )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

    def finish_admission(self, admission_id: str, *, launched: bool) -> None:
        previous = self.admission(admission_id)
        if previous.state != "LAUNCHING":
            raise EmployerHandoffConflictError("Employer launch outcome was already recorded")
        value = previous.model_copy(
            update={"state": "LAUNCHED" if launched else "UNCERTAIN", "updated_at": utc_now()}
        )
        result = self._session.execute(
            update(EmployerHandoffAdmissionRow)
            .where(
                EmployerHandoffAdmissionRow.id == admission_id,
                EmployerHandoffAdmissionRow.state == "LAUNCHING",
            )
            .values(
                state=value.state,
                updated_at=value.updated_at,
                encrypted_payload=self._cipher.encrypt_json(
                    value.model_dump(mode="json"), context=f"employer-admission:{admission_id}:v1"
                ),
            )
        )
        if cast(CursorResult[Any], result).rowcount != 1:
            self._session.rollback()
            raise EmployerHandoffConflictError("Employer launch outcome changed concurrently")
        self._session.commit()

    def is_private_session(self, session_id: str) -> bool:
        # Existence, not editable flag values, makes this session guarded.
        return self._session.get(EmployerTargetSessionRow, session_id) is not None

    def require_runtime_mutation(
        self, workflow_id: str, *, allowed_receipt_id: str | None = None
    ) -> None:
        from job_apply_pro.storage.final_submission_repository import require_runtime_mutation

        try:
            require_runtime_mutation(self._session, self._cipher, workflow_id, allowed_receipt_id)
        except ValueError as error:
            raise EmployerHandoffConflictError(str(error)) from None

    def require_operation_context(
        self,
        application_id: str,
        run_id: str,
        session_id: str,
        workflow_id: str,
        origins: list[str],
    ) -> None:
        application = self._session.get(ApplicationRow, application_id, populate_existing=True)
        run = self._session.get(SupervisedPortalRunRow, run_id, populate_existing=True)
        if (
            application is None
            or run is None
            or application.workflow_id != workflow_id
            or run.workflow_id != workflow_id
            or run.browser_session_id != session_id
            or set(run.allowed_origins_json) != set(origins)
        ):
            raise EmployerHandoffConflictError("Application, run and exact browser scope differ")

    def require_direct_scope(
        self, workflow_id: str, origins: list[str], *, allow_source_less_read: bool = False
    ) -> None:
        application = self._session.scalar(
            select(ApplicationRow).where(ApplicationRow.workflow_id == workflow_id)
        )
        if application is None:
            return
        job = self._session.get(JobRow, application.job_id)
        source_origin = _origin(job.source_url or "") if job else ""
        if not source_origin and allow_source_less_read:
            # Capture/discovery only. Every later mutation rechecks without this flag.
            return
        if not source_origin or set(origins) != {source_origin}:
            raise EmployerHandoffConflictError(
                "Employer origin requires an explicit handoff admission"
            )

    def binding(self, binding_id: str) -> EmployerDestinationBinding:
        row = self._session.get(EmployerDestinationBindingRow, binding_id, populate_existing=True)
        if row is None:
            raise EmployerHandoffConflictError("Employer destination binding is unavailable")
        value = EmployerDestinationBinding.model_validate(
            self._cipher.decrypt_json(
                row.encrypted_payload, context=f"employer-binding:{row.id}:v1"
            )
        )
        if (
            value.id != row.id
            or value.revision != row.revision
            or value.status != row.status
            or value.context.application_id != row.application_id
            or value.run_id != row.run_id
            or value.browser_session_id != row.browser_session_id
            or value.review_fingerprint != row.review_fingerprint
        ):
            raise EmployerHandoffConflictError("Employer destination binding integrity failed")
        return value

    def binding_for_session(self, session_id: str) -> EmployerDestinationBinding | None:
        row = self._session.scalar(
            select(EmployerDestinationBindingRow).where(
                EmployerDestinationBindingRow.browser_session_id == session_id
            )
        )
        return self.binding(row.id) if row is not None else None

    def save_binding(
        self, value: EmployerDestinationBinding, *, expected_revision: int | None
    ) -> None:
        if not self.is_private_session(value.browser_session_id):
            raise EmployerHandoffConflictError("Destination session has no immutable private guard")
        payload = self._cipher.encrypt_json(
            value.model_dump(mode="json"), context=f"employer-binding:{value.id}:v1"
        )
        try:
            if expected_revision is None:
                if value.revision != 1 or value.status != "PREPARED":
                    raise EmployerHandoffConflictError(
                        "New destination binding must require review"
                    )
                self._session.add(
                    EmployerDestinationBindingRow(
                        id=value.id,
                        application_id=value.context.application_id,
                        run_id=value.run_id,
                        browser_session_id=value.browser_session_id,
                        revision=value.revision,
                        status=value.status,
                        review_fingerprint=value.review_fingerprint,
                        encrypted_payload=payload,
                        created_at=value.created_at,
                        updated_at=value.updated_at,
                    )
                )
                self._session.flush()
            else:
                if value.revision != expected_revision + 1:
                    raise EmployerHandoffConflictError(
                        "Destination binding revision must advance once"
                    )
                result = self._session.execute(
                    update(EmployerDestinationBindingRow)
                    .where(
                        EmployerDestinationBindingRow.id == value.id,
                        EmployerDestinationBindingRow.revision == expected_revision,
                        EmployerDestinationBindingRow.application_id
                        == value.context.application_id,
                        EmployerDestinationBindingRow.run_id == value.run_id,
                        EmployerDestinationBindingRow.browser_session_id
                        == value.browser_session_id,
                    )
                    .values(
                        revision=value.revision,
                        status=value.status,
                        review_fingerprint=value.review_fingerprint,
                        encrypted_payload=payload,
                        updated_at=value.updated_at,
                    )
                )
                if cast(CursorResult[Any], result).rowcount != 1:
                    raise EmployerHandoffConflictError("Destination binding changed concurrently")
            revision_id = str(uuid4())
            self._session.add(
                EmployerDestinationBindingRevisionRow(
                    id=revision_id,
                    binding_id=value.id,
                    revision=value.revision,
                    status=value.status,
                    encrypted_payload=self._cipher.encrypt_json(
                        value.model_dump(mode="json"),
                        context=f"employer-binding-revision:{revision_id}:v1",
                    ),
                    created_at=value.updated_at,
                )
            )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
