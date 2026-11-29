"""Encrypted schedule-bound authority; import for SQLAlchemy metadata registration."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from job_apply_pro.storage.database import Base


class ScheduledApplicationGrantRow(Base):
    __tablename__ = "scheduled_application_grants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"))
    authorization_id: Mapped[str] = mapped_column(ForeignKey("application_authorizations.id"))
    schedule_id: Mapped[str] = mapped_column(ForeignKey("recurring_workflow_schedules.id"))
    occurrence_id: Mapped[str] = mapped_column(String(64))
    revision: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(30))
    runtime_epoch: Mapped[str] = mapped_column(String(100))
    owner_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
