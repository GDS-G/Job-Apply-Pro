"""Encrypted standing discovery and durable no-replay ledger."""

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from job_apply_pro.storage.database import Base


class RecurringSearchGrantRow(Base):
    __tablename__ = "recurring_search_grants"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    state: Mapped[str] = mapped_column(String(20))
    revision: Mapped[int] = mapped_column(Integer)
    encrypted_payload: Mapped[str] = mapped_column(Text)


class RecurringSearchOccurrenceRow(Base):
    __tablename__ = "recurring_search_occurrences"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    grant_id: Mapped[str] = mapped_column(ForeignKey("recurring_search_grants.id"), index=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    state: Mapped[str] = mapped_column(String(20))
    encrypted_payload: Mapped[str] = mapped_column(Text)
