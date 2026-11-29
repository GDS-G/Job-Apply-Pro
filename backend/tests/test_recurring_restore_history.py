"""Synthetic, read-only restore admission for recurring replay/authority history."""

import json
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import UniqueConstraint, create_engine
from sqlalchemy.orm import Session, sessionmaker

from job_apply_pro.domain.recurring_workflows import DailyWorkflowSchedule, latest_due_occurrence
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.security.keys import StaticKeyProvider
from job_apply_pro.services.backup import BackupService
from job_apply_pro.services.restore_history import require_preserved_history
from job_apply_pro.storage.database import Base
from job_apply_pro.storage.models import CandidateProfileRow
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowRepository
from job_apply_pro.storage.restore_history_policy import (
    APPLICATION_AUTHORITY_TABLES,
    EMPLOYER_HANDOFF_TABLES,
    EXACT_SETS,
    FINAL_SUBMISSION_TABLES,
    INDEXES,
    MODERN_REVISION,
    RECURRING_PREPARATION_TABLES,
    RECURRING_SEARCH_TABLES,
    RECURRING_TABLES,
    ROOTS,
    SCHEDULED_APPLICATION_TABLES,
    SEARCH_EXECUTION_TABLES,
    SEARCH_POLICY_TABLES,
    TABLES,
    UNIQUES,
)
from job_apply_pro.storage.restore_history_repository import (
    RestoreHistoryError,
    inspect_history,
    require_relational_closure,
)

PROFILE = UUID(int=1)
SCHEDULE = UUID(int=2)
NOW = datetime(2026, 10, 22, 12, tzinfo=UTC)


@pytest.fixture
def history(
    tmp_path: Path,
) -> Iterator[tuple[Path, RecurringWorkflowRepository, SensitiveDataCipher]]:
    path = tmp_path / "synthetic-current.sqlite"
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    Base.metadata.create_all(engine)
    cipher = SensitiveDataCipher(StaticKeyProvider(b"s" * 32))
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)"
        )
        connection.exec_driver_sql("INSERT INTO alembic_version VALUES (?)", (MODERN_REVISION,))
    with Session(engine) as session:
        session.add(
            CandidateProfileRow(
                id=str(PROFILE),
                display_name="Synthetic scheduling profile",
                encrypted_contact=cipher.encrypt_json(
                    {"full_name": "Synthetic fixture"}, context=f"candidate:{PROFILE}:contact"
                ),
                status="ACTIVE",
                created_at=NOW,
                updated_at=NOW,
            )
        )
        session.commit()
    repository = RecurringWorkflowRepository(sessionmaker(bind=engine, expire_on_commit=False))
    yield path, repository, cipher
    engine.dispose()


def policy(*, enabled: bool = True) -> DailyWorkflowSchedule:
    return DailyWorkflowSchedule(
        id=SCHEDULE, profile_id=PROFILE, enabled=enabled, time_zone="UTC", hour=8
    )


def guarded(current: Path, staged: Path, cipher: SensitiveDataCipher) -> None:
    before = {path: path.read_bytes() for path in (current, staged)}
    try:
        require_preserved_history(
            current,
            staged,
            cipher=cipher,
            documents=current.parent / "documents",
            staged_documents=None,
        )
    finally:
        assert {path: path.read_bytes() for path in (current, staged)} == before


@pytest.mark.parametrize("table", sorted(RECURRING_TABLES))
def test_new_compiled_descriptors_match_models_and_are_exact_roots(table: str) -> None:
    assert len(TABLES) == 68
    assert table in EXACT_SETS and table in ROOTS
    descriptor = TABLES[table]
    model = Base.metadata.tables[table]
    assert {column.name for column in descriptor.columns} == set(model.columns.keys())
    assert descriptor.key == tuple(column.name for column in model.primary_key.columns)
    assert set(descriptor.references) == {
        (foreign.parent.name, foreign.column.table.name, foreign.column.name)
        for foreign in model.foreign_keys
    }
    assert set(UNIQUES.get(table, ())) == {
        tuple(column.name for column in constraint.columns)
        for constraint in model.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert {index.name: index.columns for index in INDEXES.get(table, ())} == {
        index.name: tuple(column.name for column in index.columns) for index in model.indexes
    }
    assert BackupService.SCHEMA_REVISION == MODERN_REVISION == "20261108_0040"


def test_same_complete_policy_and_unknown_claim_backup_is_admitted(
    history: tuple[Path, RecurringWorkflowRepository, SensitiveDataCipher],
) -> None:
    path, repository, cipher = history
    repository.save_schedule(policy(), expected_revision=0)
    repository.set_profile_budget(PROFILE, 1, expected_revision=0)
    occurrence = latest_due_occurrence(policy(), NOW)
    assert occurrence is not None
    owner = repository.claim_occurrence(occurrence).owner_token
    assert owner is not None
    repository.reserve_dispatch(occurrence.id, owner, PROFILE, "a" * 64, NOW, 1)
    snapshot = inspect_history(path)
    assert snapshot.has_history
    require_relational_closure(snapshot)
    staged = path.with_name("synthetic-complete-backup.sqlite")
    shutil.copyfile(path, staged)
    guarded(path, staged, cipher)


@pytest.mark.parametrize("change", ["new_claim", "new_reservation", "pause", "budget"])
def test_older_backup_cannot_drop_claim_or_revive_prior_policy(
    history: tuple[Path, RecurringWorkflowRepository, SensitiveDataCipher], change: str
) -> None:
    path, repository, cipher = history
    repository.save_schedule(policy(), expected_revision=0)
    repository.set_profile_budget(PROFILE, 1, expected_revision=0)
    occurrence = latest_due_occurrence(policy(), NOW)
    assert occurrence is not None
    owner = None
    if change == "new_reservation":
        owner = repository.claim_occurrence(occurrence).owner_token
    staged = path.with_name("synthetic-older-backup.sqlite")
    shutil.copyfile(path, staged)
    if change == "new_claim":
        repository.claim_occurrence(occurrence)
    elif change == "new_reservation":
        assert owner is not None
        repository.reserve_dispatch(occurrence.id, owner, PROFILE, "a" * 64, NOW, 1)
    elif change == "pause":
        repository.save_schedule(policy(enabled=False), expected_revision=1)
    else:
        repository.set_profile_budget(PROFILE, 0, expected_revision=1)
    with pytest.raises(RestoreHistoryError, match="lose or change recorded history"):
        guarded(path, staged, cipher)


def test_restored_only_claim_or_authority_is_refused(
    history: tuple[Path, RecurringWorkflowRepository, SensitiveDataCipher],
) -> None:
    path, repository, cipher = history
    staged = path.with_name("synthetic-previous-empty.sqlite")
    shutil.copyfile(path, staged)
    repository.save_schedule(policy(), expected_revision=0)
    with pytest.raises(RestoreHistoryError, match="lose or change recorded history"):
        guarded(staged, path, cipher)


def test_corrupt_profile_scope_in_policy_is_refused(
    history: tuple[Path, RecurringWorkflowRepository, SensitiveDataCipher],
) -> None:
    path, repository, _cipher = history
    repository.save_schedule(policy(), expected_revision=0)
    payload = policy().model_dump(mode="json")
    payload["profile_id"] = str(UUID(int=999))
    with closing(sqlite3.connect(path)) as database, database:
        database.execute(
            "UPDATE recurring_workflow_schedules SET policy_json=?", (json.dumps(payload),)
        )
    with pytest.raises(RestoreHistoryError):
        require_relational_closure(inspect_history(path))


def test_previous0030_schema_still_admits_its_prior_history(
    history: tuple[Path, RecurringWorkflowRepository, SensitiveDataCipher],
) -> None:
    path, _repository, _cipher = history
    with closing(sqlite3.connect(path)) as database, database:
        for table in (
            *EMPLOYER_HANDOFF_TABLES,
            *SEARCH_POLICY_TABLES,
            *APPLICATION_AUTHORITY_TABLES,
            *SEARCH_EXECUTION_TABLES,
            *FINAL_SUBMISSION_TABLES,
            *SCHEDULED_APPLICATION_TABLES,
            *RECURRING_SEARCH_TABLES,
            *RECURRING_PREPARATION_TABLES,
            "scheduled_step_attempts",
            "scheduled_step_grants",
            "recurring_workflow_reservations",
            "recurring_workflow_occurrences",
            "recurring_workflow_budgets",
            "recurring_workflow_schedules",
        ):
            database.execute(f'DROP TABLE "{table}"')
        database.execute("UPDATE alembic_version SET version_num='20260915_0030'")
        database.execute(
            "INSERT INTO communication_configurations VALUES (?, ?, ?)",
            ("synthetic", "opaque inspection-only fixture", NOW.isoformat()),
        )
    snapshot = inspect_history(path)
    assert snapshot.revision == "20260915_0030" and snapshot.has_history
    assert all(not snapshot.tables[table] for table in RECURRING_TABLES)
    # This explicitly tests schema/history interpretation, not ciphertext
    # authentication or admission of the deliberately opaque fixture above.
