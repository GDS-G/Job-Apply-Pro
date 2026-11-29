"""Retain single-use exact final submission admission and reconciliation."""

import sqlalchemy as sa
from alembic import op

revision = "20261107_0037"
down_revision = "20261105_0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "final_submission_receipts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "application_id", sa.String(36), sa.ForeignKey("applications.id"), nullable=False
        ),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("candidate_profiles.id"), nullable=False
        ),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("jobs.id"), nullable=False),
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
        sa.UniqueConstraint("application_id", name="uq_final_submission_application"),
        sa.UniqueConstraint("profile_id", "job_id", name="uq_final_submission_profile_job"),
    )


def downgrade() -> None:
    if op.get_bind().execute(sa.text("SELECT 1 FROM final_submission_receipts LIMIT 1")).first():
        raise RuntimeError("Final submission history must be preserved before downgrade")
    op.drop_table("final_submission_receipts")
