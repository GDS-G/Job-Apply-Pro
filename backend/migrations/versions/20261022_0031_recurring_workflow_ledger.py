"""Persist offline recurring schedule policy and committed ownership history."""

import sqlalchemy as sa
from alembic import op

revision = "20261022_0031"
down_revision = "20260915_0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recurring_workflow_schedules",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("policy_json", sa.JSON(), nullable=False),
        sa.CheckConstraint("revision >= 1", name="ck_recurring_schedule_revision"),
    )
    op.create_index(
        "ix_recurring_workflow_schedules_profile_id", "recurring_workflow_schedules", ["profile_id"]
    )
    op.create_table(
        "recurring_workflow_budgets",
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), primary_key=True
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("daily_cap", sa.Integer(), nullable=False),
        sa.CheckConstraint("revision >= 1", name="ck_recurring_budget_revision"),
        sa.CheckConstraint("daily_cap >= 0 AND daily_cap <= 100", name="ck_recurring_budget_cap"),
    )
    op.create_table(
        "recurring_workflow_occurrences",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "schedule_id",
            sa.String(36),
            sa.ForeignKey("recurring_workflow_schedules.id"),
            nullable=False,
        ),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("schedule_revision", sa.Integer(), nullable=False),
        sa.Column("owner_token", sa.String(36), nullable=False),
        sa.Column("occurrence_json", sa.JSON(), nullable=False),
        sa.Column("summary_json", sa.JSON(none_as_null=True), nullable=True),
        sa.UniqueConstraint("schedule_id", "profile_id", "local_date", name="uq_recurring_day"),
    )
    op.create_index(
        "ix_recurring_workflow_occurrences_profile_id",
        "recurring_workflow_occurrences",
        ["profile_id"],
    )
    op.create_table(
        "recurring_workflow_reservations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "occurrence_id",
            sa.String(64),
            sa.ForeignKey("recurring_workflow_occurrences.id"),
            nullable=False,
        ),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column("canonical_identity", sa.String(64), nullable=False),
        sa.Column("budget_day", sa.Date(), nullable=False),
        sa.Column("reserved_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("profile_id", "canonical_identity", name="uq_recurring_profile_job"),
    )
    op.create_index(
        "ix_recurring_reservations_budget",
        "recurring_workflow_reservations",
        ["profile_id", "budget_day"],
    )


def downgrade() -> None:
    names = (
        "recurring_workflow_reservations",
        "recurring_workflow_occurrences",
        "recurring_workflow_budgets",
        "recurring_workflow_schedules",
    )
    connection = op.get_bind()
    for name in names:
        # Names are source-owned constants, never database/user supplied SQL.
        if connection.execute(sa.text(f"SELECT 1 FROM {name} LIMIT 1")).first() is not None:
            raise RuntimeError(
                "Recurring workflow policy or history prevents downgrade; preserve the records"
            )
    op.drop_index("ix_recurring_reservations_budget", table_name="recurring_workflow_reservations")
    op.drop_table("recurring_workflow_reservations")
    op.drop_index(
        "ix_recurring_workflow_occurrences_profile_id", table_name="recurring_workflow_occurrences"
    )
    op.drop_table("recurring_workflow_occurrences")
    op.drop_table("recurring_workflow_budgets")
    op.drop_index(
        "ix_recurring_workflow_schedules_profile_id", table_name="recurring_workflow_schedules"
    )
    op.drop_table("recurring_workflow_schedules")
