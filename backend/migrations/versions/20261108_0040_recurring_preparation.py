"""Immutable local preparation from recurring discovery; no new execution authority."""

import sqlalchemy as sa
from alembic import op

revision = "20261108_0040"
down_revision = "20261107_0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recurring_search_preparations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column(
            "occurrence_id",
            sa.String(64),
            sa.ForeignKey("recurring_search_occurrences.id"),
            nullable=False,
        ),
        sa.Column("canonical_identity", sa.String(64), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "profile_id", "canonical_identity", name="uq_recurring_preparation_candidate_identity"
        ),
    )
    op.create_index(
        "ix_recurring_search_preparations_profile_id",
        "recurring_search_preparations",
        ["profile_id"],
    )


def downgrade() -> None:
    if (
        op.get_bind()
        .execute(sa.text("SELECT 1 FROM recurring_search_preparations LIMIT 1"))
        .first()
        is not None
    ):
        raise RuntimeError("Local preparation provenance must be preserved")
    op.drop_table("recurring_search_preparations")
