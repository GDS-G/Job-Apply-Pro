"""Local-only restore retention for revocable one-use step authority."""

import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from job_apply_pro.domain.recurring_workflows import latest_due_occurrence
from job_apply_pro.domain.scheduled_steps import (
    ScheduledStepGrant,
    ScheduledStepGrantRequest,
    ScheduledStepReport,
)
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.storage.models import ApplicationRow, JobRow, ScheduledStepGrantRow
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowRepository
from job_apply_pro.storage.restore_history_policy import (
    APPLICATION_AUTHORITY_TABLES,
    EMPLOYER_HANDOFF_TABLES,
    EXACT_SETS,
    FINAL_SUBMISSION_TABLES,
    MODERN_REVISION,
    RECURRING_PREPARATION_TABLES,
    RECURRING_SEARCH_TABLES,
    ROOTS,
    SCHEDULED_APPLICATION_TABLES,
    SCHEDULED_STEP_TABLES,
    SEARCH_EXECUTION_TABLES,
    SEARCH_POLICY_TABLES,
    TABLES,
)
from job_apply_pro.storage.restore_history_repository import (
    RestoreHistoryError,
    inspect_history,
    require_relational_closure,
)
from test_recurring_restore_history import NOW, PROFILE, SCHEDULE, guarded, policy
from test_recurring_restore_history import history as history

GRANT = UUID(int=30)
APPLICATION = str(UUID(int=31))
JOB = str(UUID(int=32))
CANONICAL = hashlib.sha256(
    json.dumps(["reviewed_fixture", "fixture-1"], separators=(",", ":")).encode()
).hexdigest()


def seed_grant(path: Path, repository: RecurringWorkflowRepository) -> ScheduledStepGrant:
    repository.save_schedule(policy(), expected_revision=0)
    repository.set_profile_budget(PROFILE, 5, expected_revision=0)
    grant = ScheduledStepGrant(
        request=ScheduledStepGrantRequest.model_validate(
            {
                "id": str(GRANT),
                "profile_id": str(PROFILE),
                "schedule_id": str(SCHEDULE),
                "schedule_revision": 1,
                "budget_revision": 1,
                "source_review_fingerprint": "c" * 64,
                "approval": {
                    "application_id": APPLICATION,
                    "run_id": "synthetic-run",
                    "control_key": "email",
                    "action": "REVIEW_FIELD",
                    "review_page_fingerprint": "synthetic-page",
                    "plan_review_fingerprint": "d" * 64,
                    "field_approval": {
                        "binding_id": "synthetic-binding",
                        "review_page_fingerprint": "synthetic-page",
                        "confirmation_phrase": "EXECUTE APPROVED FIELD",
                    },
                },
                "expires_at": (NOW + timedelta(hours=1)).isoformat(),
                "confirmation_phrase": "AUTHORIZE THIS SCHEDULED STEP",
            }
        ),
        revision=1,
        canonical_identity=CANONICAL,
        issued_at=NOW,
    )
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    try:
        with Session(engine) as session:
            session.add(
                JobRow(
                    id=JOB,
                    source="reviewed_fixture",
                    external_id="fixture-1",
                    employer="Synthetic",
                    title="Fixture",
                    description_hash="b" * 64,
                    discovered_at=NOW,
                )
            )
            session.add(
                ApplicationRow(
                    id=APPLICATION,
                    workflow_id="synthetic-workflow",
                    profile_id=str(PROFILE),
                    job_id=JOB,
                    state="DISCOVERED",
                    created_at=NOW,
                    updated_at=NOW,
                )
            )
            session.flush()
            session.add(
                ScheduledStepGrantRow(
                    id=str(GRANT),
                    profile_id=str(PROFILE),
                    schedule_id=str(SCHEDULE),
                    application_id=APPLICATION,
                    revision=1,
                    revoked=False,
                    grant_json=grant.model_dump(mode="json"),
                )
            )
            session.commit()
    finally:
        engine.dispose()
    return grant


def consume(path: Path, repository: RecurringWorkflowRepository, status: str = "ADMITTED") -> None:
    occurrence = latest_due_occurrence(policy(), NOW)
    assert occurrence is not None
    owner = repository.claim_occurrence(occurrence).owner_token
    assert owner is not None
    repository.reserve_dispatch(occurrence.id, owner, PROFILE, CANONICAL, NOW, 1)
    report = ScheduledStepReport.model_validate(
        {
            "grant_id": str(GRANT),
            "occurrence_id": occurrence.id,
            "status": status,
            "observed_at": NOW.isoformat(),
        }
    )
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "INSERT INTO scheduled_step_attempts VALUES (?, ?, ?, ?)",
            (str(GRANT), occurrence.id, str(UUID(int=40)), report.model_dump_json()),
        )


@pytest.mark.parametrize("table", sorted(SCHEDULED_STEP_TABLES))
def test_scheduled_authority_tables_are_exact_restore_roots(table: str) -> None:
    assert table in TABLES and table in EXACT_SETS and table in ROOTS
    assert MODERN_REVISION == "20261108_0040"


@pytest.mark.parametrize(
    "status", [None, "ADMITTED", "UNCERTAIN", "VERIFIED_CAPTURE_REQUIRED", "BLOCKED"]
)
def test_complete_grant_and_attempt_history_can_be_preserved(
    history: tuple[Path, RecurringWorkflowRepository, SensitiveDataCipher], status: str | None
) -> None:
    path, repository, cipher = history
    seed_grant(path, repository)
    if status is not None:
        consume(path, repository, status)
    snapshot = inspect_history(path)
    require_relational_closure(snapshot)
    staged = path.with_name("complete-grant-backup.sqlite")
    shutil.copyfile(path, staged)
    guarded(path, staged, cipher)


@pytest.mark.parametrize("change", ["revoke", "consume", "uncertain"])
def test_restore_cannot_revive_grant_or_remove_consumed_attempt(
    history: tuple[Path, RecurringWorkflowRepository, SensitiveDataCipher], change: str
) -> None:
    path, repository, cipher = history
    grant = seed_grant(path, repository)
    staged = path.with_name("older-grant-backup.sqlite")
    shutil.copyfile(path, staged)
    if change == "revoke":
        revoked = grant.model_copy(update={"revision": 2, "revoked": True})
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE scheduled_step_grants SET revision=2, revoked=1, grant_json=?",
                (revoked.model_dump_json(),),
            )
    else:
        consume(path, repository, "UNCERTAIN" if change == "uncertain" else "ADMITTED")
    with pytest.raises(RestoreHistoryError, match="lose or change recorded history"):
        guarded(path, staged, cipher)
    with pytest.raises(RestoreHistoryError, match="lose or change recorded history"):
        guarded(staged, path, cipher)


@pytest.mark.parametrize(
    "change", ["profile", "revision", "canonical", "expiry", "owner", "report", "reservation"]
)
def test_corrupt_grant_or_attempt_scope_is_refused(
    history: tuple[Path, RecurringWorkflowRepository, SensitiveDataCipher], change: str
) -> None:
    path, repository, _ = history
    grant = seed_grant(path, repository)
    consume(path, repository)
    payload = grant.model_dump(mode="json")
    with closing(sqlite3.connect(path)) as db, db:
        if change in {"profile", "revision", "canonical", "expiry"}:
            if change == "profile":
                payload["request"]["profile_id"] = str(UUID(int=999))
            elif change == "revision":
                payload["revision"] = 2
            elif change == "canonical":
                payload["canonical_identity"] = "f" * 64
            else:
                payload["request"]["expires_at"] = (NOW + timedelta(days=8)).isoformat()
            db.execute("UPDATE scheduled_step_grants SET grant_json=?", (json.dumps(payload),))
        elif change == "owner":
            db.execute("UPDATE scheduled_step_attempts SET owner_token='invalid'")
        elif change == "report":
            report = json.loads(
                db.execute("SELECT report_json FROM scheduled_step_attempts").fetchone()[0]
            )
            report["grant_id"] = str(UUID(int=999))
            db.execute("UPDATE scheduled_step_attempts SET report_json=?", (json.dumps(report),))
        else:
            db.execute("DELETE FROM recurring_workflow_reservations")
    before = path.read_bytes()
    with pytest.raises(RestoreHistoryError):
        require_relational_closure(inspect_history(path))
    assert path.read_bytes() == before


def test_previous0031_schema_remains_inspectable_without_new_authority(
    history: tuple[Path, RecurringWorkflowRepository, SensitiveDataCipher],
) -> None:
    path, repository, _ = history
    repository.save_schedule(policy(), expected_revision=0)
    with closing(sqlite3.connect(path)) as db, db:
        for table in (
            EMPLOYER_HANDOFF_TABLES
            | SEARCH_POLICY_TABLES
            | APPLICATION_AUTHORITY_TABLES
            | SEARCH_EXECUTION_TABLES
            | FINAL_SUBMISSION_TABLES
            | SCHEDULED_APPLICATION_TABLES
            | RECURRING_SEARCH_TABLES
            | RECURRING_PREPARATION_TABLES
        ):
            db.execute(f'DROP TABLE "{table}"')
        db.execute("DROP TABLE scheduled_step_attempts")
        db.execute("DROP TABLE scheduled_step_grants")
        db.execute("UPDATE alembic_version SET version_num='20261022_0031'")
    snapshot = inspect_history(path)
    assert snapshot.revision == "20261022_0031"
    assert snapshot.has_history
    require_relational_closure(snapshot)
    assert all(not snapshot.tables[table] for table in SCHEDULED_STEP_TABLES)
