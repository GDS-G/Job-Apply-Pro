"""Exact application grants and durable one-use effect receipts."""

import sqlalchemy as sa
from alembic import op

revision = "20261105_0035"
down_revision = "20261105_0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "application_authorizations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "application_id", sa.String(36), sa.ForeignKey("applications.id"), nullable=False
        ),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column(
            "run_id", sa.String(36), sa.ForeignKey("supervised_portal_runs.id"), nullable=False
        ),
        sa.Column(
            "browser_session_id",
            sa.String(36),
            sa.ForeignKey("browser_sessions.id"),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("review_fingerprint", sa.String(64), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "application_authorization_revisions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "authorization_id",
            sa.String(36),
            sa.ForeignKey("application_authorizations.id"),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "authorization_id", "revision", name="uq_application_authority_revision"
        ),
    )
    op.create_table(
        "application_authorization_steps",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "authorization_id",
            sa.String(36),
            sa.ForeignKey("application_authorizations.id"),
            nullable=False,
        ),
        sa.Column(
            "application_id", sa.String(36), sa.ForeignKey("applications.id"), nullable=False
        ),
        sa.Column("authorization_revision", sa.Integer(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("operation_key", sa.String(64), nullable=False),
        sa.Column("state", sa.String(30), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "authorization_id", "operation_key", name="uq_application_authority_operation"
        ),
        sa.UniqueConstraint(
            "authorization_id", "sequence", name="uq_application_authority_step_sequence"
        ),
    )


def downgrade() -> None:
    tables = (
        "application_authorization_steps",
        "application_authorization_revisions",
        "application_authorizations",
    )
    for table in tables:
        if op.get_bind().execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first() is not None:
            raise RuntimeError("Application authority history must be preserved before downgrade")
    for table in tables:
        op.drop_table(table)
