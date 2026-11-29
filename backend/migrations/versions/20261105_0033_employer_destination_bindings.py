"""Exact employer handoff admission and revisioned destination-job authority."""

import sqlalchemy as sa
from alembic import op

revision = "20261105_0033"
down_revision = "20261105_0032"
branch_labels = None
depends_on = None


def fk(name: str, target: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(36), sa.ForeignKey(target), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "employer_handoff_admissions",
        sa.Column("id", sa.String(36), primary_key=True),
        fk("application_id", "applications.id"),
        fk("source_run_id", "supervised_portal_runs.id"),
        fk("source_session_id", "browser_sessions.id"),
        fk("target_session_id", "browser_sessions.id", nullable=True),
        sa.Column("state", sa.String(30), nullable=False),
        sa.Column("review_fingerprint", sa.String(64), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_employer_handoff_admissions_application_id",
        "employer_handoff_admissions",
        ["application_id"],
    )
    op.create_table(
        "employer_target_sessions",
        sa.Column(
            "session_id", sa.String(36), sa.ForeignKey("browser_sessions.id"), primary_key=True
        ),
        fk("admission_id", "employer_handoff_admissions.id"),
        sa.Column("private_navigation", sa.Boolean(), nullable=False),
        sa.Column("requires_destination_binding", sa.Boolean(), nullable=False),
        sa.Column("recovery_policy", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("admission_id"),
    )
    op.create_table(
        "employer_destination_bindings",
        sa.Column("id", sa.String(36), primary_key=True),
        fk("application_id", "applications.id"),
        fk("run_id", "supervised_portal_runs.id"),
        fk("browser_session_id", "browser_sessions.id"),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("review_fingerprint", sa.String(64), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("revision >= 1", name="ck_employer_binding_revision"),
        sa.UniqueConstraint("browser_session_id"),
    )
    op.create_index(
        "ix_employer_destination_bindings_application_id",
        "employer_destination_bindings",
        ["application_id"],
    )
    op.create_table(
        "employer_destination_binding_revisions",
        sa.Column("id", sa.String(36), primary_key=True),
        fk("binding_id", "employer_destination_bindings.id"),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("encrypted_payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("revision >= 1", name="ck_employer_binding_history_revision"),
        sa.UniqueConstraint("binding_id", "revision", name="uq_employer_binding_revision"),
    )


def downgrade() -> None:
    tables = (
        "employer_destination_binding_revisions",
        "employer_destination_bindings",
        "employer_target_sessions",
        "employer_handoff_admissions",
    )
    for table in tables:
        if op.get_bind().execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first() is not None:
            raise RuntimeError(
                "Employer admission and destination authority history must be preserved"
            )
    for table in tables:
        op.drop_table(table)
