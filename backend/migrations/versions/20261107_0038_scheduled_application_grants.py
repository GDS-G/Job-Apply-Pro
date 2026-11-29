"""Durable, one-use scheduled invocation of already reviewed application authority."""

import sqlalchemy as sa
from alembic import op

revision = "20261107_0038"
down_revision = "20261107_0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scheduled_application_grants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column(
            "application_id", sa.String(36), sa.ForeignKey("applications.id"), nullable=False
        ),
        sa.Column(
            "authorization_id",
            sa.String(36),
            sa.ForeignKey("application_authorizations.id"),
            nullable=False,
        ),
        sa.Column(
            "schedule_id",
            sa.String(36),
            sa.ForeignKey("recurring_workflow_schedules.id"),
            nullable=False,
        ),
        sa.Column("occurrence_id", sa.String(64), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(30), nullable=False),
        sa.Column("runtime_epoch", sa.String(100), nullable=False),
        sa.Column("owner_token", sa.String(36), nullable=True),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_scheduled_application_grants_profile_id", "scheduled_application_grants", ["profile_id"]
    )


def downgrade() -> None:
    if (
        op.get_bind().execute(sa.text("SELECT 1 FROM scheduled_application_grants LIMIT 1")).first()
        is not None
    ):
        raise RuntimeError(
            "Scheduled authority and replay evidence must be preserved before downgrade"
        )
    op.drop_table("scheduled_application_grants")
