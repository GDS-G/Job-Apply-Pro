"""Standing read-only discovery authority and non-replay occurrence history."""

import sqlalchemy as sa
from alembic import op

revision = "20261107_0039"
down_revision = "20261107_0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recurring_search_grants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
    )
    op.create_index(
        "ix_recurring_search_grants_profile_id", "recurring_search_grants", ["profile_id"]
    )
    op.create_table(
        "recurring_search_occurrences",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "grant_id", sa.String(36), sa.ForeignKey("recurring_search_grants.id"), nullable=False
        ),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
    )
    op.create_index(
        "ix_recurring_search_occurrences_grant_id", "recurring_search_occurrences", ["grant_id"]
    )
    op.create_index(
        "ix_recurring_search_occurrences_profile_id", "recurring_search_occurrences", ["profile_id"]
    )


def downgrade() -> None:
    for table in ("recurring_search_occurrences", "recurring_search_grants"):
        if op.get_bind().execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first() is not None:
            raise RuntimeError("Recurring search authority and replay evidence must be preserved")
    op.drop_table("recurring_search_occurrences")
    op.drop_table("recurring_search_grants")
