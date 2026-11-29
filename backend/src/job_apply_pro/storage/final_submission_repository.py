"""Encrypted terminal application admission. No browser effects inside transactions."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import cast
from uuid import uuid4

from sqlalchemy import CursorResult, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from job_apply_pro.domain.final_submission import (
    FinalSubmissionApproval,
    FinalSubmissionEvent,
    FinalSubmissionPreview,
    FinalSubmissionReceipt,
)
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.storage.final_submission_models import FinalSubmissionReceiptRow
from job_apply_pro.storage.models import (
    ApplicationAuthorizationStepRow,
    ApplicationRow,
    BrowserSessionRow,
    ExternalEffectOperationRow,
    SupervisedPortalRunRow,
)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class FinalSubmissionConflictError(ValueError):
    pass


class FinalSubmissionRepository:
    def __init__(self, sessions: Callable[[], Session], cipher: SensitiveDataCipher) -> None:
        self.sessions, self.cipher = sessions, cipher

    def _decode(self, row: FinalSubmissionReceiptRow) -> FinalSubmissionReceipt:
        value = FinalSubmissionReceipt.model_validate(
            self.cipher.decrypt_json(row.encrypted_payload, context=f"final-submission:{row.id}:v1")
        )
        c = value.preview.context
        if (
            value.id,
            c.application_id,
            c.profile_id,
            c.job_id,
            c.run_id,
            c.browser_session_id,
            len(value.events),
            value.status,
            value.preview.review_fingerprint,
            value.events[0].occurred_at,
            value.events[-1].occurred_at,
        ) != (
            row.id,
            row.application_id,
            row.profile_id,
            row.job_id,
            row.run_id,
            row.browser_session_id,
            row.revision,
            row.status,
            row.review_fingerprint,
            _utc(row.created_at),
            _utc(row.updated_at),
        ):
            raise FinalSubmissionConflictError("Final submission history is inconsistent")
        return value

    def get(self, receipt_id: str) -> FinalSubmissionReceipt:
        with self.sessions() as db:
            row = db.get(FinalSubmissionReceiptRow, receipt_id)
            if row is None:
                raise LookupError("Final submission receipt is unavailable")
            return self._decode(row)

    def list_for_application(self, application_id: str) -> list[FinalSubmissionReceipt]:
        with self.sessions() as db:
            return [
                self._decode(row)
                for row in db.scalars(
                    select(FinalSubmissionReceiptRow).where(
                        FinalSubmissionReceiptRow.application_id == application_id
                    )
                )
            ]

    def _available(self, db: Session, preview: FinalSubmissionPreview) -> None:
        c = preview.context
        prior = db.scalar(
            select(FinalSubmissionReceiptRow.id).where(
                or_(
                    FinalSubmissionReceiptRow.application_id == c.application_id,
                    (FinalSubmissionReceiptRow.profile_id == c.profile_id)
                    & (FinalSubmissionReceiptRow.job_id == c.job_id),
                )
            )
        )
        unresolved = db.scalar(
            select(ApplicationAuthorizationStepRow.id).where(
                ApplicationAuthorizationStepRow.application_id == c.application_id,
                ApplicationAuthorizationStepRow.state.in_(["ADMITTED", "DISPATCHING", "UNCERTAIN"]),
            )
        )
        legacy = db.scalar(
            select(SupervisedPortalRunRow.id).where(
                SupervisedPortalRunRow.workflow_id == c.workflow_id,
                SupervisedPortalRunRow.state.in_(["SUBMISSION_UNCERTAIN", "SUBMISSION_CONFIRMED"]),
            )
        )
        pending_effect = db.scalar(
            select(ExternalEffectOperationRow.id)
            .join(BrowserSessionRow, BrowserSessionRow.id == ExternalEffectOperationRow.subject_id)
            .where(
                ExternalEffectOperationRow.subject_type == "browser_session",
                BrowserSessionRow.workflow_id == c.workflow_id,
                ExternalEffectOperationRow.status.in_(
                    ["ADMITTED", "PREPARED", "DISPATCHING", "UNCERTAIN"]
                ),
            )
        )
        if (
            prior is not None
            or unresolved is not None
            or legacy is not None
            or pending_effect is not None
        ):
            raise FinalSubmissionConflictError(
                "An existing or unresolved application effect prevents another submission"
            )

    def require_available(self, preview: FinalSubmissionPreview) -> None:
        with self.sessions() as db:
            self._available(db, preview)

    def admit(
        self, preview: FinalSubmissionPreview, approval: FinalSubmissionApproval, now: datetime
    ) -> FinalSubmissionReceipt:
        value = FinalSubmissionReceipt(
            id=str(uuid4()),
            preview=preview,
            approval=approval,
            events=(
                FinalSubmissionEvent(status="DISPATCHING", occurred_at=now, reason="APPROVED"),
            ),
        )
        c = preview.context
        try:
            with self.sessions() as db, db.begin():
                self._available(db, preview)
                db.add(
                    FinalSubmissionReceiptRow(
                        id=value.id,
                        application_id=c.application_id,
                        profile_id=c.profile_id,
                        job_id=c.job_id,
                        run_id=c.run_id,
                        browser_session_id=c.browser_session_id,
                        revision=1,
                        status=value.status,
                        review_fingerprint=preview.review_fingerprint,
                        encrypted_payload=self.cipher.encrypt_json(
                            value.model_dump(mode="json"), context=f"final-submission:{value.id}:v1"
                        ),
                        created_at=now,
                        updated_at=now,
                    )
                )
        except IntegrityError:
            raise FinalSubmissionConflictError(
                "This application already consumed final approval"
            ) from None
        return value

    def append(
        self, receipt: FinalSubmissionReceipt, event: FinalSubmissionEvent
    ) -> FinalSubmissionReceipt:
        value = FinalSubmissionReceipt.model_validate(
            receipt.model_dump() | {"events": (*receipt.events, event)}
        )
        with self.sessions() as db, db.begin():
            current = db.get(FinalSubmissionReceiptRow, receipt.id)
            if current is None or self._decode(current) != receipt:
                raise FinalSubmissionConflictError("Final receipt changed; refresh its history")
            result = db.execute(
                update(FinalSubmissionReceiptRow)
                .where(
                    FinalSubmissionReceiptRow.id == receipt.id,
                    FinalSubmissionReceiptRow.revision == len(receipt.events),
                    FinalSubmissionReceiptRow.encrypted_payload == current.encrypted_payload,
                )
                .values(
                    revision=len(value.events),
                    status=value.status,
                    updated_at=event.occurred_at,
                    encrypted_payload=self.cipher.encrypt_json(
                        value.model_dump(mode="json"), context=f"final-submission:{value.id}:v1"
                    ),
                )
            )
            if cast(CursorResult[tuple[object, ...]], result).rowcount != 1:
                raise FinalSubmissionConflictError("Final receipt changed concurrently")
        return value


def require_runtime_mutation(
    session: Session,
    cipher: SensitiveDataCipher,
    workflow_id: str,
    allowed_receipt_id: str | None = None,
) -> None:
    """Read-only terminal guard, shared by ordinary and legacy mutation boundaries."""
    applications = list(
        session.scalars(select(ApplicationRow).where(ApplicationRow.workflow_id == workflow_id))
    )
    repository = FinalSubmissionRepository(lambda: session, cipher)
    for app in applications:
        matches = session.scalars(
            select(FinalSubmissionReceiptRow).where(
                or_(
                    FinalSubmissionReceiptRow.application_id == app.id,
                    (FinalSubmissionReceiptRow.profile_id == app.profile_id)
                    & (FinalSubmissionReceiptRow.job_id == app.job_id),
                )
            )
        )
        for row in matches:
            receipt = repository._decode(row)
            if not (
                allowed_receipt_id is not None
                and receipt.id == allowed_receipt_id
                and receipt.status == "DISPATCHING"
                and receipt.preview.context.workflow_id == workflow_id
                and receipt.preview.context.application_id == app.id
            ):
                raise FinalSubmissionConflictError(
                    "Final submission admission permanently blocks further application mutations"
                )
