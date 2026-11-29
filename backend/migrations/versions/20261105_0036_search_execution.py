"""First-class search-only workflow admission and encrypted capture provenance."""

import sqlalchemy as sa
from alembic import op

revision = "20261105_0036"
down_revision = "20261105_0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "candidate_search_executions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column(
            "policy_id",
            sa.String(36),
            sa.ForeignKey("candidate_search_policies.id"),
            nullable=False,
        ),
        sa.Column("policy_revision", sa.Integer(), nullable=False),
        sa.Column("workflow_id", sa.String(100), nullable=False, unique=True),
        # Reserved before launch, so no FK to a not-yet-created browser session.
        sa.Column("browser_session_id", sa.String(36), nullable=False, unique=True),
        sa.Column("state", sa.String(30), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_candidate_search_executions_profile_id", "candidate_search_executions", ["profile_id"]
    )


def downgrade() -> None:
    if (
        op.get_bind().execute(sa.text("SELECT 1 FROM candidate_search_executions LIMIT 1")).first()
        is not None
    ):
        raise RuntimeError(
            "Search execution provenance must be explicitly preserved before downgrade"
        )
    op.drop_table("candidate_search_executions")
