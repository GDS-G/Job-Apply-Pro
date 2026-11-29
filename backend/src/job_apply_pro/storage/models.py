from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from job_apply_pro.storage.database import Base
from job_apply_pro.storage.final_submission_models import (
    FinalSubmissionReceiptRow as FinalSubmissionReceiptRow,
)
from job_apply_pro.storage.recurring_preparation_models import (
    RecurringPreparationRow as RecurringPreparationRow,
)
from job_apply_pro.storage.recurring_search_models import (
    RecurringSearchGrantRow as RecurringSearchGrantRow,
)
from job_apply_pro.storage.recurring_search_models import (
    RecurringSearchOccurrenceRow as RecurringSearchOccurrenceRow,
)
from job_apply_pro.storage.scheduled_application_models import (
    ScheduledApplicationGrantRow as ScheduledApplicationGrantRow,
)


class RecurringWorkflowScheduleRow(Base):
    __tablename__ = "recurring_workflow_schedules"
    __table_args__ = (CheckConstraint("revision >= 1", name="ck_recurring_schedule_revision"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    policy_json: Mapped[dict[str, object]] = mapped_column(JSON)


class RecurringWorkflowBudgetRow(Base):
    __tablename__ = "recurring_workflow_budgets"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_recurring_budget_revision"),
        CheckConstraint("daily_cap >= 0 AND daily_cap <= 100", name="ck_recurring_budget_cap"),
    )

    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer)
    daily_cap: Mapped[int] = mapped_column(Integer)


class RecurringWorkflowOccurrenceRow(Base):
    __tablename__ = "recurring_workflow_occurrences"
    __table_args__ = (
        UniqueConstraint("schedule_id", "profile_id", "local_date", name="uq_recurring_day"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    schedule_id: Mapped[str] = mapped_column(ForeignKey("recurring_workflow_schedules.id"))
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    local_date: Mapped[date] = mapped_column(Date)
    schedule_revision: Mapped[int] = mapped_column(Integer)
    owner_token: Mapped[str] = mapped_column(String(36))
    occurrence_json: Mapped[dict[str, object]] = mapped_column(JSON)
    summary_json: Mapped[dict[str, object] | None] = mapped_column(
        JSON(none_as_null=True), nullable=True
    )


class RecurringWorkflowReservationRow(Base):
    __tablename__ = "recurring_workflow_reservations"
    __table_args__ = (
        UniqueConstraint("profile_id", "canonical_identity", name="uq_recurring_profile_job"),
        Index("ix_recurring_reservations_budget", "profile_id", "budget_day"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    occurrence_id: Mapped[str] = mapped_column(ForeignKey("recurring_workflow_occurrences.id"))
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"))
    canonical_identity: Mapped[str] = mapped_column(String(64))
    budget_day: Mapped[date] = mapped_column(Date)
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class WorkflowEventRow(Base):
    __tablename__ = "workflow_events"
    __table_args__ = (
        UniqueConstraint("workflow_id", "sequence", name="uq_workflow_event_sequence"),
        Index("ix_workflow_events_workflow_occurred", "workflow_id", "occurred_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(String(100), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    prior_state: Mapped[str] = mapped_column(String(40))
    next_state: Mapped[str] = mapped_column(String(40))
    actor: Mapped[str] = mapped_column(String(100))
    cause: Mapped[str] = mapped_column(Text)
    verification: Mapped[str] = mapped_column(String(20))
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CandidateProfileRow(Base):
    __tablename__ = "candidate_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200))
    encrypted_contact: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EvidenceSourceRow(Base):
    __tablename__ = "evidence_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    document_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("document_versions.id"), nullable=True, index=True
    )
    source_type: Mapped[str] = mapped_column(String(60))
    source_label: Mapped[str] = mapped_column(String(255), default="Imported source")
    source_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CandidateClaimRow(Base):
    __tablename__ = "candidate_claims"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    evidence_source_id: Mapped[str | None] = mapped_column(
        ForeignKey("evidence_sources.id"), nullable=True
    )
    canonical_key: Mapped[str] = mapped_column(String(160), index=True)
    statement: Mapped[str] = mapped_column(Text)
    claim_type: Mapped[str] = mapped_column(String(80))
    value_json: Mapped[dict[str, object]] = mapped_column(JSON)
    source_location: Mapped[str | None] = mapped_column(String(500), nullable=True)
    context_json: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    confidence: Mapped[float] = mapped_column(Float)
    verification_status: Mapped[str] = mapped_column(String(20), index=True)
    permitted_use: Mapped[str] = mapped_column(String(30))
    sensitivity: Mapped[str] = mapped_column(String(20))
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    superseded_by_id: Mapped[str | None] = mapped_column(
        ForeignKey("candidate_claims.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DocumentRow(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    display_name: Mapped[str] = mapped_column(String(200))
    variant_label: Mapped[str] = mapped_column(String(120), default="General")
    job_family_tags_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DocumentVersionRow(Base):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version", name="uq_document_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    file_name: Mapped[str] = mapped_column(String(255))
    media_type: Mapped[str] = mapped_column(String(100))
    sha256: Mapped[str] = mapped_column(String(64))
    storage_path: Mapped[str] = mapped_column(Text)
    encrypted_extraction: Mapped[str] = mapped_column(Text)
    parser_version: Mapped[str] = mapped_column(String(100))
    page_count: Mapped[int] = mapped_column(Integer)
    character_count: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DocumentGenerationAuditRow(Base):
    __tablename__ = "document_generation_audits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    document_version_id: Mapped[str] = mapped_column(
        ForeignKey("document_versions.id"), unique=True, index=True
    )
    kind: Mapped[str] = mapped_column(String(30))
    output_format: Mapped[str] = mapped_column(String(20))
    template: Mapped[str] = mapped_column(String(30), default="PROFESSIONAL")
    ranking_mode: Mapped[str] = mapped_column(String(30), default="DETERMINISTIC")
    ranking_method: Mapped[str] = mapped_column(String(80), default="DETERMINISTIC_TOKEN_OVERLAP")
    review_fingerprint: Mapped[str] = mapped_column(String(64))
    evidence_claim_ids_json: Mapped[list[str]] = mapped_column(JSON)
    requirement_ids_json: Mapped[list[str]] = mapped_column(JSON)
    missing_required_requirements_json: Mapped[list[str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class JobRow(Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("source", "external_id", name="uq_job_source_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source: Mapped[str] = mapped_column(String(80))
    external_id: Mapped[str] = mapped_column(String(200))
    employer: Mapped[str] = mapped_column(String(200), index=True)
    title: Mapped[str] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_hash: Mapped[str] = mapped_column(String(64))
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class JobDiscoverySnapshotRow(Base):
    __tablename__ = "job_discovery_snapshots"

    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), primary_key=True)
    review_fingerprint: Mapped[str] = mapped_column(String(64))
    review_json: Mapped[dict[str, object]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class JobRequirementRow(Base):
    __tablename__ = "job_requirements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    category: Mapped[str] = mapped_column(String(60))
    text: Mapped[str] = mapped_column(Text)
    required: Mapped[bool] = mapped_column(Boolean)
    evidence_json: Mapped[dict[str, object]] = mapped_column(JSON)


class JobReadinessReviewRow(Base):
    __tablename__ = "job_readiness_reviews"
    __table_args__ = (
        UniqueConstraint("application_id", "kind", "revision", name="uq_readiness_review_revision"),
        UniqueConstraint(
            "application_id", "kind", "request_fingerprint", name="uq_readiness_review_request"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    revision: Mapped[int] = mapped_column(Integer)
    request_fingerprint: Mapped[str] = mapped_column(String(64))
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FitScoreRow(Base):
    __tablename__ = "fit_scores"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    score: Mapped[float] = mapped_column(Float)
    explanation_json: Mapped[dict[str, object]] = mapped_column(JSON)
    model_version: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ApplicationRow(Base):
    __tablename__ = "applications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    state: Mapped[str] = mapped_column(String(40))
    selected_document_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("document_versions.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DocumentSelectionAuditRow(Base):
    __tablename__ = "document_selection_audits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"))
    document_version_id: Mapped[str] = mapped_column(ForeignKey("document_versions.id"))
    score: Mapped[float] = mapped_column(Float)
    review_fingerprint: Mapped[str] = mapped_column(String(64))
    criteria_json: Mapped[dict[str, object]] = mapped_column(JSON)
    reasons_json: Mapped[list[str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ApplicationAnswerRow(Base):
    __tablename__ = "application_answers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    profile_id: Mapped[str | None] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    encrypted_question: Mapped[str | None] = mapped_column(Text)
    encrypted_normalized_question: Mapped[str | None] = mapped_column(Text)
    canonical_field: Mapped[str] = mapped_column(String(160))
    answer_kind: Mapped[str] = mapped_column(String(40), default="SHORT_TEXT")
    validation_rules_json: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    encrypted_value: Mapped[str] = mapped_column(Text)
    provenance: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(40), default="LEGACY_REVIEW_REQUIRED")
    source_type: Mapped[str] = mapped_column(String(40), default="LEGACY")
    source_answer_id: Mapped[str | None] = mapped_column(String(36))
    library_answer_id: Mapped[str | None] = mapped_column(ForeignKey("answer_library.id"))
    evidence_claim_ids_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    retrieval_results_json: Mapped[list[dict[str, object]]] = mapped_column(JSON, default=list)
    provider_id: Mapped[str | None] = mapped_column(String(80))
    model_id: Mapped[str | None] = mapped_column(String(120))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    policy_version: Mapped[str] = mapped_column(String(40), default="answer-drafting/1.0")
    confidence: Mapped[float] = mapped_column(Float)
    encrypted_generated_value: Mapped[str | None] = mapped_column(Text)
    character_limit: Mapped[int] = mapped_column(Integer, default=20_000)
    character_limit_applied: Mapped[bool] = mapped_column(Boolean, default=False)
    limitations_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    user_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    reuse_permission: Mapped[str] = mapped_column(String(30), default="APPLICATIONS")
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApplicationFieldBindingRow(Base):
    __tablename__ = "application_field_bindings"
    __table_args__ = (
        UniqueConstraint(
            "application_id",
            "page_fingerprint",
            "control_key",
            name="uq_application_field_binding_control",
        ),
        Index(
            "ix_application_field_bindings_application_created",
            "application_id",
            "created_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    application_answer_id: Mapped[str] = mapped_column(
        ForeignKey("application_answers.id"), index=True
    )
    answer_revision: Mapped[int] = mapped_column(Integer)
    portal: Mapped[str] = mapped_column(String(80))
    page_fingerprint: Mapped[str] = mapped_column(String(200))
    control_key: Mapped[str] = mapped_column(String(200))
    control_kind: Mapped[str] = mapped_column(String(40))
    encrypted_label: Mapped[str] = mapped_column(Text)
    encrypted_options: Mapped[str] = mapped_column(Text)
    required: Mapped[bool] = mapped_column(Boolean, default=False)
    canonical_field: Mapped[str] = mapped_column(String(160))
    confidence: Mapped[float] = mapped_column(Float)
    binding_source: Mapped[str] = mapped_column(String(40))
    answer_source: Mapped[str] = mapped_column(String(40))
    answer_kind: Mapped[str] = mapped_column(String(40))
    validation_rules_json: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    automation_permission: Mapped[str] = mapped_column(String(40))
    review_fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ApplicationFieldExecutionRow(Base):
    __tablename__ = "application_field_executions"
    __table_args__ = (
        Index(
            "ix_application_field_executions_application_created",
            "application_id",
            "created_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    binding_id: Mapped[str] = mapped_column(ForeignKey("application_field_bindings.id"), index=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    application_answer_id: Mapped[str] = mapped_column(
        ForeignKey("application_answers.id"), index=True
    )
    answer_revision: Mapped[int] = mapped_column(Integer)
    supervised_run_id: Mapped[str] = mapped_column(
        ForeignKey("supervised_portal_runs.id"), index=True
    )
    browser_session_id: Mapped[str] = mapped_column(ForeignKey("browser_sessions.id"), index=True)
    portal: Mapped[str] = mapped_column(String(80))
    page_fingerprint_before: Mapped[str] = mapped_column(String(200))
    page_fingerprint_after: Mapped[str] = mapped_column(String(200))
    control_key: Mapped[str] = mapped_column(String(200))
    action_kind: Mapped[str] = mapped_column(String(40))
    verified: Mapped[bool] = mapped_column(Boolean)
    action_fingerprint: Mapped[str] = mapped_column(String(64))
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SubmittedDocumentEvidenceRow(Base):
    __tablename__ = "submitted_document_evidence"
    __table_args__ = (
        UniqueConstraint(
            "application_id",
            "document_version_id",
            "role",
            "upload_fingerprint",
            name="uq_submitted_document_capture",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    document_version_id: Mapped[str] = mapped_column(ForeignKey("document_versions.id"))
    role: Mapped[str] = mapped_column(String(30))
    file_name: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64))
    upload_fingerprint: Mapped[str] = mapped_column(String(200))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AnswerLibraryRow(Base):
    __tablename__ = "answer_library"
    __table_args__ = (Index("ix_answer_library_profile_updated", "profile_id", "updated_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    canonical_field: Mapped[str] = mapped_column(String(160), index=True)
    encrypted_question: Mapped[str] = mapped_column(Text)
    encrypted_answer: Mapped[str] = mapped_column(Text)
    evidence_claim_ids_json: Mapped[list[str]] = mapped_column(JSON)
    confidence: Mapped[float] = mapped_column(Float)
    approved: Mapped[bool] = mapped_column(Boolean)
    locked: Mapped[bool] = mapped_column(Boolean)
    reuse_permission: Mapped[str] = mapped_column(String(30))
    provenance_json: Mapped[dict[str, object]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AnswerLibraryRevisionRow(Base):
    __tablename__ = "answer_library_revisions"
    __table_args__ = (
        UniqueConstraint("answer_id", "revision", name="uq_answer_library_revision"),
        Index("ix_answer_library_revisions_answer_created", "answer_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    answer_id: Mapped[str] = mapped_column(ForeignKey("answer_library.id"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    encrypted_question: Mapped[str] = mapped_column(Text)
    canonical_field: Mapped[str] = mapped_column(String(160))
    encrypted_answer: Mapped[str] = mapped_column(Text)
    evidence_claim_ids_json: Mapped[list[str]] = mapped_column(JSON)
    confidence: Mapped[float] = mapped_column(Float)
    approved: Mapped[bool] = mapped_column(Boolean)
    locked: Mapped[bool] = mapped_column(Boolean)
    reuse_permission: Mapped[str] = mapped_column(String(30))
    provenance_json: Mapped[dict[str, object]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RetrievalChunkRow(Base):
    __tablename__ = "retrieval_chunks"
    __table_args__ = (
        UniqueConstraint("source_type", "source_id", name="uq_retrieval_chunk_source"),
        Index("ix_retrieval_chunks_profile_source", "profile_id", "source_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    source_type: Mapped[str] = mapped_column(String(30))
    source_id: Mapped[str] = mapped_column(String(36))
    canonical_key: Mapped[str] = mapped_column(String(160))
    encrypted_content: Mapped[str] = mapped_column(Text)
    token_hashes_json: Mapped[list[str]] = mapped_column(JSON)
    vector_json: Mapped[list[float]] = mapped_column(JSON)
    permitted_use: Mapped[str] = mapped_column(String(30))
    evidence_claim_ids_json: Mapped[list[str]] = mapped_column(JSON)
    provenance_json: Mapped[dict[str, object]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class WorkflowCheckpointRow(Base):
    __tablename__ = "workflow_checkpoints"
    __table_args__ = (
        UniqueConstraint("workflow_id", "sequence", name="uq_workflow_checkpoint_sequence"),
        Index("ix_workflow_checkpoints_latest", "workflow_id", "sequence"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(String(100))
    sequence: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(40))
    page_fingerprint: Mapped[str] = mapped_column(String(200))
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BrowserSessionRow(Base):
    __tablename__ = "browser_sessions"
    __table_args__ = (Index("ix_browser_sessions_workflow_updated", "workflow_id", "updated_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(String(100), index=True)
    engine: Mapped[str] = mapped_column(String(20))
    profile_name: Mapped[str] = mapped_column(String(80))
    user_data_dir: Mapped[str] = mapped_column(Text)
    artifact_dir: Mapped[str] = mapped_column(Text)
    headless: Mapped[bool] = mapped_column(Boolean)
    state: Mapped[str] = mapped_column(String(30), index=True)
    current_url: Mapped[str] = mapped_column(Text)
    allowed_origins_json: Mapped[list[str]] = mapped_column(JSON)
    last_observation_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    trace_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BrowserActionRow(Base):
    __tablename__ = "browser_actions"
    __table_args__ = (
        UniqueConstraint("session_id", "sequence", name="uq_browser_action_sequence"),
        Index("ix_browser_actions_session_created", "session_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("browser_sessions.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    action_json: Mapped[dict[str, object]] = mapped_column(JSON)
    verified: Mapped[bool] = mapped_column(Boolean)
    attempts: Mapped[int] = mapped_column(Integer)
    observation_json: Mapped[dict[str, object]] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ExternalEffectOperationRow(Base):
    __tablename__ = "external_effect_operations"
    __table_args__ = (
        UniqueConstraint("claim_fingerprint", name="uq_external_effect_operation_claim"),
        Index(
            "ix_external_effect_operation_subject",
            "subject_type",
            "subject_id",
            "created_at",
        ),
        Index("ix_external_effect_operation_recovery", "status", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    claim_fingerprint: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(40), index=True)
    subject_type: Mapped[str] = mapped_column(String(40))
    subject_id: Mapped[str] = mapped_column(String(200))
    actor: Mapped[str] = mapped_column(String(200))
    request_fingerprint: Mapped[str] = mapped_column(String(64))
    policy_version: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), index=True)
    result_reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    result_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExternalEffectAttemptRow(Base):
    __tablename__ = "external_effect_attempts"
    __table_args__ = (
        UniqueConstraint("operation_id", "sequence", name="uq_external_effect_attempt_sequence"),
        Index("ix_external_effect_attempt_recovery", "status", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    operation_id: Mapped[str] = mapped_column(
        ForeignKey("external_effect_operations.id"), index=True
    )
    sequence: Mapped[int] = mapped_column(Integer)
    provider: Mapped[str] = mapped_column(String(200))
    target_code: Mapped[str] = mapped_column(String(200))
    request_fingerprint: Mapped[str] = mapped_column(String(64))
    native_key_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    result_reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    result_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_micros: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExternalEffectReconciliationRow(Base):
    __tablename__ = "external_effect_reconciliations"
    __table_args__ = (
        UniqueConstraint("attempt_id", name="uq_external_effect_reconciliation_attempt"),
        Index("ix_external_effect_reconciliations_created", "created_at"),
    )

    operation_id: Mapped[str] = mapped_column(
        ForeignKey("external_effect_operations.id"), primary_key=True
    )
    attempt_id: Mapped[str] = mapped_column(ForeignKey("external_effect_attempts.id"))
    kind: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(40))
    encrypted_payload: Mapped[str] = mapped_column(Text)
    source_page_fingerprint: Mapped[str] = mapped_column(String(200))
    evidence_reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    evidence_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result_page_fingerprint: Mapped[str | None] = mapped_column(String(200), nullable=True)
    policy_version: Mapped[str] = mapped_column(String(200))
    actor: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ModelInvocationRow(Base):
    __tablename__ = "model_invocations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    task_type: Mapped[str] = mapped_column(String(80))
    provider: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(120))
    prompt_version: Mapped[str] = mapped_column(String(80))
    schema_version: Mapped[str] = mapped_column(String(80))
    input_hash: Mapped[str] = mapped_column(String(64))
    cache_key: Mapped[str] = mapped_column(String(64), index=True)
    classification: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_micros: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    route_json: Mapped[list[str]] = mapped_column(JSON)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AICacheRow(Base):
    __tablename__ = "ai_cache"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    profile_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    classification: Mapped[str] = mapped_column(String(40))
    encrypted_response: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MediaCleanupRow(Base):
    __tablename__ = "ai_media_cleanup"
    __table_args__ = (
        Index("ix_ai_media_cleanup_account", "account_fingerprint", "state", "provider_id"),
        Index("ix_ai_media_cleanup_recovery", "state", "lease_until", "next_attempt_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(80))
    account_fingerprint: Mapped[str] = mapped_column(String(64))
    owner_token: Mapped[str] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(String(40))
    encrypted_resource: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    reason: Mapped[str | None] = mapped_column(String(80), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PortalRunRow(Base):
    __tablename__ = "portal_runs"
    __table_args__ = (Index("ix_portal_runs_workflow_updated", "workflow_id", "updated_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    portal: Mapped[str] = mapped_column(String(40))
    capabilities_json: Mapped[list[str]] = mapped_column(JSON)
    workflow_id: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    browser_session_id: Mapped[str] = mapped_column(ForeignKey("browser_sessions.id"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    state: Mapped[str] = mapped_column(String(40), index=True)
    portal_origin: Mapped[str] = mapped_column(Text)
    query: Mapped[str] = mapped_column(String(200))
    deduplicated: Mapped[bool] = mapped_column(Boolean)
    qualification_json: Mapped[dict[str, object]] = mapped_column(JSON)
    selected_document_version_id: Mapped[str] = mapped_column(ForeignKey("document_versions.id"))
    field_mappings_json: Mapped[list[dict[str, object]]] = mapped_column(JSON)
    review_fingerprint: Mapped[str] = mapped_column(String(200))
    submission_evidence_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    trace_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SupervisedPortalRunRow(Base):
    __tablename__ = "supervised_portal_runs"
    __table_args__ = (
        Index("ix_supervised_portal_runs_workflow_updated", "workflow_id", "updated_at"),
        UniqueConstraint("browser_session_id", name="uq_supervised_portal_browser_session"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    portal: Mapped[str] = mapped_column(String(40), index=True)
    workflow_id: Mapped[str] = mapped_column(String(100), index=True)
    browser_session_id: Mapped[str] = mapped_column(ForeignKey("browser_sessions.id"), index=True)
    state: Mapped[str] = mapped_column(String(40), index=True)
    current_url: Mapped[str] = mapped_column(Text)
    allowed_origins_json: Mapped[list[str]] = mapped_column(JSON)
    page_fingerprint: Mapped[str] = mapped_column(String(200))
    current_match_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    disposition: Mapped[str] = mapped_column(String(50))
    intervention_reasons_json: Mapped[list[str]] = mapped_column(JSON)
    trace_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SupervisedPortalStepEvidenceRow(Base):
    __tablename__ = "supervised_portal_step_evidence"
    __table_args__ = (
        UniqueConstraint("run_id", "sequence", name="uq_supervised_portal_step_sequence"),
        Index("ix_supervised_portal_step_run_created", "run_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("supervised_portal_runs.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    disposition: Mapped[str] = mapped_column(String(50))
    capability: Mapped[str | None] = mapped_column(String(40), nullable=True)
    page_type: Mapped[str] = mapped_column(String(100))
    before_fingerprint: Mapped[str] = mapped_column(String(200))
    after_fingerprint: Mapped[str] = mapped_column(String(200))
    action_kind: Mapped[str | None] = mapped_column(String(40), nullable=True)
    action_fingerprint: Mapped[str] = mapped_column(String(64))
    verified: Mapped[bool] = mapped_column(Boolean)
    intervention_reasons_json: Mapped[list[str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ChallengeSessionRow(Base):
    __tablename__ = "challenge_sessions"
    __table_args__ = (Index("ix_challenge_sessions_workflow_updated", "workflow_id", "updated_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(String(100), index=True)
    browser_session_id: Mapped[str] = mapped_column(ForeignKey("browser_sessions.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)
    status: Mapped[str] = mapped_column(String(40), index=True)
    snapshot_json: Mapped[dict[str, object]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ChallengeEventRow(Base):
    __tablename__ = "challenge_events"
    __table_args__ = (
        UniqueConstraint("session_id", "sequence", name="uq_challenge_event_sequence"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("challenge_sessions.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(80))
    details_json: Mapped[dict[str, object]] = mapped_column(JSON)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CommunicationRecordRow(Base):
    __tablename__ = "communication_records"
    __table_args__ = (
        UniqueConstraint(
            "provider",
            "source_account_key",
            "source_connection_fingerprint",
            "provider_message_id",
            name="uq_communication_account_message",
        ),
        Index("ix_communication_received", "received_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), index=True)
    provider_message_id: Mapped[str] = mapped_column(String(500))
    source_account_key: Mapped[str] = mapped_column(String(64), default="0" * 64)
    source_connection_fingerprint: Mapped[str] = mapped_column(String(64), default="0" * 64)
    provider_thread_id: Mapped[str] = mapped_column(String(500), index=True)
    category: Mapped[str] = mapped_column(String(50), index=True)
    workflow_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    requires_review: Mapped[bool] = mapped_column(Boolean)
    encrypted_analysis: Mapped[str] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CommunicationConfigurationRow(Base):
    __tablename__ = "communication_configurations"

    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    encrypted_configuration: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ProviderSyncStateRow(Base):
    __tablename__ = "provider_sync_states"

    provider: Mapped[str] = mapped_column(String(40), primary_key=True)
    encrypted_cursor: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ProviderCalendarEventRow(Base):
    __tablename__ = "provider_calendar_events"
    __table_args__ = (
        UniqueConstraint(
            "provider",
            "event_fingerprint",
            name="uq_provider_calendar_event_fingerprint",
        ),
        Index("ix_provider_calendar_event_window", "provider", "starts_at", "ends_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), index=True)
    event_fingerprint: Mapped[str] = mapped_column(String(64))
    binding_fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    encrypted_event: Mapped[str] = mapped_column(Text)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OAuthCredentialRow(Base):
    __tablename__ = "oauth_credentials"

    credential_reference: Mapped[str] = mapped_column(String(200), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    encrypted_token_set: Mapped[str] = mapped_column(Text)
    granted_scopes_json: Mapped[list[str]] = mapped_column(JSON)
    account_hint: Mapped[str | None] = mapped_column(String(200), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OAuthAuthorizationSessionRow(Base):
    __tablename__ = "oauth_authorization_sessions"

    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), index=True)
    client_id: Mapped[str] = mapped_column(String(500))
    redirect_uri: Mapped[str] = mapped_column(Text)
    requested_scopes_json: Mapped[list[str]] = mapped_column(JSON)
    encrypted_code_verifier: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OutboundDraftRow(Base):
    __tablename__ = "outbound_drafts"
    __table_args__ = (Index("ix_outbound_drafts_workflow_updated", "workflow_id", "updated_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    analysis_id: Mapped[str] = mapped_column(ForeignKey("communication_records.id"), index=True)
    workflow_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(40))
    provider_thread_id: Mapped[str] = mapped_column(String(500))
    category: Mapped[str] = mapped_column(String(50))
    policy: Mapped[str] = mapped_column(String(30))
    document_version_ids_json: Mapped[list[str]] = mapped_column(JSON)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CalendarMutationPlanRow(Base):
    __tablename__ = "calendar_mutation_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), index=True)
    workflow_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(40))
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CommunicationMutationAuditRow(Base):
    __tablename__ = "communication_mutation_audits"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_communication_mutation_idempotency"),
        Index("ix_communication_mutation_status_occurred", "status", "occurred_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    provider: Mapped[str] = mapped_column(String(40), index=True)
    resource_id: Mapped[str] = mapped_column(String(100), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(200))
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(30), index=True)
    confirmed_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    provider_resource_id: Mapped[str | None] = mapped_column(String(500), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MailSendClaimRow(Base):
    __tablename__ = "mail_send_claims"

    draft_id: Mapped[str] = mapped_column(ForeignKey("outbound_drafts.id"), primary_key=True)
    audit_id: Mapped[str] = mapped_column(
        ForeignKey("communication_mutation_audits.id"), unique=True
    )


class CalendarMutationClaimRow(Base):
    __tablename__ = "calendar_mutation_claims"

    plan_id: Mapped[str] = mapped_column(ForeignKey("calendar_mutation_plans.id"), primary_key=True)
    audit_id: Mapped[str] = mapped_column(
        ForeignKey("communication_mutation_audits.id"), unique=True
    )


class FollowUpRow(Base):
    __tablename__ = "communication_follow_ups"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_communication_follow_up_dedupe"),
        Index("ix_communication_follow_up_due", "status", "due_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(String(100), index=True)
    reason: Mapped[str] = mapped_column(String(500))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    channel: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30), index=True)
    dedupe_key: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BackupManifestRow(Base):
    __tablename__ = "backup_manifests"
    __table_args__ = (Index("ix_backup_manifests_status_created", "status", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    status: Mapped[str] = mapped_column(String(30), index=True)
    archive_path: Mapped[str] = mapped_column(Text)
    archive_sha256: Mapped[str] = mapped_column(String(64))
    manifest_json: Mapped[dict[str, object]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BackupScheduleRow(Base):
    __tablename__ = "backup_schedules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    label: Mapped[str] = mapped_column(String(200))
    categories_json: Mapped[list[str]] = mapped_column(JSON)
    interval_hours: Mapped[int] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, index=True)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RestorePlanRow(Base):
    __tablename__ = "restore_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    backup_id: Mapped[str] = mapped_column(ForeignKey("backup_manifests.id"), index=True)
    status: Mapped[str] = mapped_column(String(30), index=True)
    plan_json: Mapped[dict[str, object]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ErrorRecordRow(Base):
    __tablename__ = "error_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workflow_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    classification: Mapped[str] = mapped_column(String(40))
    component: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(200))
    sanitized_context_json: Mapped[dict[str, object]] = mapped_column(JSON)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ScheduledStepGrantRow(Base):
    __tablename__ = "scheduled_step_grants"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"))
    schedule_id: Mapped[str] = mapped_column(ForeignKey("recurring_workflow_schedules.id"))
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"))
    revision: Mapped[int] = mapped_column(Integer)
    revoked: Mapped[bool] = mapped_column(Boolean)
    grant_json: Mapped[dict[str, object]] = mapped_column(JSON)


class ScheduledStepAttemptRow(Base):
    __tablename__ = "scheduled_step_attempts"
    grant_id: Mapped[str] = mapped_column(ForeignKey("scheduled_step_grants.id"), primary_key=True)
    occurrence_id: Mapped[str] = mapped_column(ForeignKey("recurring_workflow_occurrences.id"))
    owner_token: Mapped[str] = mapped_column(String(36))
    report_json: Mapped[dict[str, object]] = mapped_column(JSON)


class EmployerHandoffAdmissionRow(Base):
    __tablename__ = "employer_handoff_admissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    source_run_id: Mapped[str] = mapped_column(ForeignKey("supervised_portal_runs.id"))
    source_session_id: Mapped[str] = mapped_column(ForeignKey("browser_sessions.id"))
    target_session_id: Mapped[str | None] = mapped_column(
        ForeignKey("browser_sessions.id"), nullable=True
    )
    state: Mapped[str] = mapped_column(String(30))
    review_fingerprint: Mapped[str] = mapped_column(String(64))
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EmployerTargetSessionRow(Base):
    __tablename__ = "employer_target_sessions"

    session_id: Mapped[str] = mapped_column(ForeignKey("browser_sessions.id"), primary_key=True)
    admission_id: Mapped[str] = mapped_column(
        ForeignKey("employer_handoff_admissions.id"), unique=True
    )
    private_navigation: Mapped[bool] = mapped_column(Boolean)
    requires_destination_binding: Mapped[bool] = mapped_column(Boolean)
    recovery_policy: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EmployerDestinationBindingRow(Base):
    __tablename__ = "employer_destination_bindings"
    __table_args__ = (CheckConstraint("revision >= 1", name="ck_employer_binding_revision"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("supervised_portal_runs.id"))
    browser_session_id: Mapped[str] = mapped_column(ForeignKey("browser_sessions.id"), unique=True)
    revision: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30))
    review_fingerprint: Mapped[str] = mapped_column(String(64))
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EmployerDestinationBindingRevisionRow(Base):
    __tablename__ = "employer_destination_binding_revisions"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_employer_binding_history_revision"),
        UniqueConstraint("binding_id", "revision", name="uq_employer_binding_revision"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    binding_id: Mapped[str] = mapped_column(ForeignKey("employer_destination_bindings.id"))
    revision: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30))
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ProviderAccountBindingRow(Base):
    __tablename__ = "provider_account_bindings"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    binding_json: Mapped[dict[str, object]] = mapped_column(JSON)


class CandidateSearchPolicyRow(Base):
    __tablename__ = "candidate_search_policies"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    account_binding_id: Mapped[str] = mapped_column(ForeignKey("provider_account_bindings.id"))
    revision: Mapped[int] = mapped_column(Integer)
    policy_json: Mapped[dict[str, object]] = mapped_column(JSON)


class ApplicationAuthorizationRow(Base):
    __tablename__ = "application_authorizations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"))
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"))
    run_id: Mapped[str] = mapped_column(ForeignKey("supervised_portal_runs.id"))
    browser_session_id: Mapped[str] = mapped_column(ForeignKey("browser_sessions.id"))
    revision: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30))
    review_fingerprint: Mapped[str] = mapped_column(String(64))
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ApplicationAuthorizationRevisionRow(Base):
    __tablename__ = "application_authorization_revisions"
    __table_args__ = (
        UniqueConstraint("authorization_id", "revision", name="uq_application_authority_revision"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    authorization_id: Mapped[str] = mapped_column(ForeignKey("application_authorizations.id"))
    revision: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30))
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ApplicationAuthorizationStepRow(Base):
    __tablename__ = "application_authorization_steps"
    __table_args__ = (
        UniqueConstraint(
            "authorization_id", "operation_key", name="uq_application_authority_operation"
        ),
        UniqueConstraint(
            "authorization_id", "sequence", name="uq_application_authority_step_sequence"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    authorization_id: Mapped[str] = mapped_column(ForeignKey("application_authorizations.id"))
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"))
    authorization_revision: Mapped[int] = mapped_column(Integer)
    sequence: Mapped[int] = mapped_column(Integer)
    operation_key: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(30))
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CandidateSearchExecutionRow(Base):
    __tablename__ = "candidate_search_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    policy_id: Mapped[str] = mapped_column(ForeignKey("candidate_search_policies.id"))
    policy_revision: Mapped[int] = mapped_column(Integer)
    workflow_id: Mapped[str] = mapped_column(String(100), unique=True)
    browser_session_id: Mapped[str] = mapped_column(String(36), unique=True)
    state: Mapped[str] = mapped_column(String(30))
    revision: Mapped[int] = mapped_column(Integer)
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
