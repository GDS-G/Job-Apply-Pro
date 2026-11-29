"""Recompute grant evidence from current local records, never caller supplied values."""

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_apply_pro.domain.application_authorization import ApprovedAnswerPin, authority_fingerprint
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.storage.database import Base
from job_apply_pro.storage.knowledge_repository import _application_answer
from job_apply_pro.storage.models import (
    AnswerLibraryRow,
    ApplicationAnswerRow,
    CandidateClaimRow,
    DocumentRow,
    DocumentVersionRow,
    JobDiscoverySnapshotRow,
    JobReadinessReviewRow,
    JobRow,
)


def record_payload(row: Base) -> dict[str, object]:
    return {
        column.name: value.isoformat() if isinstance(value, (datetime, date)) else value
        for column in row.__table__.columns
        for value in [getattr(row, column.name)]
    }


def answer_pin(row: ApplicationAnswerRow, cipher: SensitiveDataCipher) -> ApprovedAnswerPin:
    record = _application_answer(row)
    question = (
        cipher.decrypt_bytes(
            record.encrypted_question, context=f"application-answer:{record.id}:question"
        ).decode()
        if record.encrypted_question
        else ""
    )
    return ApprovedAnswerPin(
        answer_id=record.id,
        revision=record.revision,
        content_fingerprint=authority_fingerprint(record.model_dump(mode="json")),
        canonical_field=record.canonical_field,
        question_fingerprint=authority_fingerprint(
            {"question": " ".join(question.casefold().split())}
        ),
    )


def scope_fingerprints(
    session: Session,
    profile_id: str,
    application_id: str,
    job_id: str,
    answers: tuple[ApprovedAnswerPin, ...],
    document_version_id: str | None,
) -> tuple[str, str]:
    reviews = list(
        session.scalars(
            select(JobReadinessReviewRow)
            .where(JobReadinessReviewRow.application_id == application_id)
            .order_by(JobReadinessReviewRow.kind, JobReadinessReviewRow.revision)
        )
    )
    readiness = authority_fingerprint({"reviews": [record_payload(row) for row in reviews]})
    # Include all candidate evidence: a changed fact can invalidate an older
    # generated review even when a particular answer has no explicit claim IDs.
    claims = list(
        session.scalars(
            select(CandidateClaimRow)
            .where(CandidateClaimRow.profile_id == profile_id)
            .order_by(CandidateClaimRow.id)
        )
    )
    claim_by_id = {claim.id: claim for claim in claims}
    libraries: dict[str, object] = {}
    for pin in answers:
        answer = session.get(ApplicationAnswerRow, pin.answer_id)
        if answer is None:
            raise ValueError("Reviewed answer disappeared")
        for claim_id in answer.evidence_claim_ids_json:
            claim = claim_by_id.get(claim_id)
            if (
                claim is None
                or claim.verification_status != "VERIFIED"
                or claim.permitted_use not in {"APPLICATIONS", "ANY"}
                or claim.superseded_by_id is not None
            ):
                raise ValueError("Answer evidence is no longer approved for applications")
        if answer.library_answer_id:
            library = session.get(AnswerLibraryRow, answer.library_answer_id)
            if (
                library is None
                or library.profile_id != profile_id
                or not library.approved
                or library.reuse_permission not in {"APPLICATIONS", "ANY"}
            ):
                raise ValueError("Source library answer is no longer approved")
            libraries[library.id] = record_payload(library)
    source = session.get(JobDiscoverySnapshotRow, job_id)
    job = session.get(JobRow, job_id)
    if source is None or job is None:
        raise ValueError("Saved source disappeared")
    document_payload: dict[str, object] | None = None
    if document_version_id:
        version = session.get(DocumentVersionRow, document_version_id)
        document = session.get(DocumentRow, version.document_id) if version else None
        if (
            version is None
            or document is None
            or document.profile_id != profile_id
            or document.archived
        ):
            raise ValueError("Selected immutable document is no longer available")
        document_payload = {
            "version": record_payload(version),
            "document": record_payload(document),
        }
    evidence = authority_fingerprint(
        {
            "claims": [record_payload(row) for row in claims],
            "libraries": libraries,
            "source": record_payload(source),
            "job": record_payload(job),
            "document": document_payload,
        }
    )
    return readiness, evidence


def current_source_fingerprint(session: Session, cipher: SensitiveDataCipher, job_id: str) -> str:
    from job_apply_pro.services.job_readiness import fingerprint
    from job_apply_pro.storage.job_readiness_repository import JobReadinessRepository
    from job_apply_pro.storage.repositories import JobRepository

    job = JobRepository(session).get(job_id)
    source = JobReadinessRepository(session, cipher).source(job_id)
    if job is None or source is None:
        raise ValueError("Reviewed job source is unavailable")
    return fingerprint(
        {"job": job.model_dump(mode="json"), "source": source.model_dump(mode="json")}
    )
