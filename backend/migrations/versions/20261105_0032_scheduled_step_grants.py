"""Durable explicit non-final scheduled-step grants and one-use attempts."""

import sqlalchemy as sa
from alembic import op

revision = "20261105_0032"
down_revision = "20261022_0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scheduled_step_grants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column(
            "schedule_id",
            sa.String(36),
            sa.ForeignKey("recurring_workflow_schedules.id"),
            nullable=False,
        ),
        sa.Column(
            "application_id", sa.String(36), sa.ForeignKey("applications.id"), nullable=False
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("revoked", sa.Boolean(), nullable=False),
        sa.Column("grant_json", sa.JSON(), nullable=False),
    )
    op.create_table(
        "scheduled_step_attempts",
        sa.Column(
            "grant_id", sa.String(36), sa.ForeignKey("scheduled_step_grants.id"), primary_key=True
        ),
        sa.Column(
            "occurrence_id",
            sa.String(64),
            sa.ForeignKey("recurring_workflow_occurrences.id"),
            nullable=False,
        ),
        sa.Column("owner_token", sa.String(36), nullable=False),
        sa.Column("report_json", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    for table in ("scheduled_step_attempts", "scheduled_step_grants"):
        if op.get_bind().execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first() is not None:
            raise RuntimeError("Scheduled authority and attempt history must be preserved")
    op.drop_table("scheduled_step_attempts")
    op.drop_table("scheduled_step_grants")
