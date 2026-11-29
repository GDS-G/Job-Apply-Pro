"""Durable scoped provider account bindings and revisioned search policies."""

import sqlalchemy as sa
from alembic import op

revision = "20261105_0034"
down_revision = "20261105_0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "provider_account_bindings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("binding_json", sa.JSON(), nullable=False),
    )
    op.create_index(
        "ix_provider_account_bindings_profile_id", "provider_account_bindings", ["profile_id"]
    )
    op.create_table(
        "candidate_search_policies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column(
            "account_binding_id",
            sa.String(36),
            sa.ForeignKey("provider_account_bindings.id"),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("policy_json", sa.JSON(), nullable=False),
    )
    op.create_index(
        "ix_candidate_search_policies_profile_id", "candidate_search_policies", ["profile_id"]
    )


def downgrade() -> None:
    for table in ("candidate_search_policies", "provider_account_bindings"):
        if op.get_bind().execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first() is not None:
            raise RuntimeError("Search configuration must be explicitly preserved before downgrade")
    op.drop_table("candidate_search_policies")
    op.drop_table("provider_account_bindings")
