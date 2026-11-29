"""Single-use final submission ledger, separate from multi-step application grants."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from job_apply_pro.storage.database import Base


class FinalSubmissionReceiptRow(Base):
    __tablename__ = "final_submission_receipts"
    __table_args__ = (
        UniqueConstraint("application_id", name="uq_final_submission_application"),
        UniqueConstraint("profile_id", "job_id", name="uq_final_submission_profile_job"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"))
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"))
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"))
    run_id: Mapped[str] = mapped_column(ForeignKey("supervised_portal_runs.id"))
    browser_session_id: Mapped[str] = mapped_column(ForeignKey("browser_sessions.id"))
    revision: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30))
    review_fingerprint: Mapped[str] = mapped_column(String(64))
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
