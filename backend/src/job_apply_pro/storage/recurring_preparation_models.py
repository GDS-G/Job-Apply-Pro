"""Immutable encrypted preparation receipts, candidate-scoped and deduplicated."""

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from job_apply_pro.storage.database import Base


class RecurringPreparationRow(Base):
    __tablename__ = "recurring_search_preparations"
    __table_args__ = (
        UniqueConstraint(
            "profile_id", "canonical_identity", name="uq_recurring_preparation_candidate_identity"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id"), index=True)
    occurrence_id: Mapped[str] = mapped_column(ForeignKey("recurring_search_occurrences.id"))
    canonical_identity: Mapped[str] = mapped_column(String(64))
    encrypted_payload: Mapped[str] = mapped_column(Text)
