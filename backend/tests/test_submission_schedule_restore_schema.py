"""Exact reviewed schema gates for submission and scheduled admission barriers."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from job_apply_pro.config import get_settings
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.security.keys import StaticKeyProvider
from job_apply_pro.services.backup import BackupService
from job_apply_pro.services.restore_history import ENCRYPTED, require_preserved_history
from job_apply_pro.storage.restore_history_policy import (
    COMPATIBLE_HISTORY_REVISIONS,
    EXACT_SETS,
    FINAL_SUBMISSION_TABLES,
    MODERN_REVISION,
    RECURRING_PREPARATION_TABLES,
    RECURRING_SEARCH_TABLES,
    ROOTS,
    SCHEDULED_APPLICATION_TABLES,
)
from job_apply_pro.storage.restore_history_repository import (
    RestoreHistoryError,
    inspect_history,
)
from test_recurring_restore_history import history as history
from test_search_policy_restore import History, admit

NEW_TABLES = FINAL_SUBMISSION_TABLES | SCHEDULED_APPLICATION_TABLES


def test_new_authority_and_replay_barriers_are_exact_roots() -> None:
    assert NEW_TABLES <= EXACT_SETS and NEW_TABLES <= ROOTS
    assert ENCRYPTED["final_submission_receipts"] == {
        "encrypted_payload": ("final-submission:{id}:v1", True)
    }
    assert ENCRYPTED["scheduled_application_grants"] == {
        "encrypted_payload": ("scheduled-application:{id}:v1", True)
    }
    assert BackupService.SCHEMA_REVISION == MODERN_REVISION == "20261108_0040"
    assert (
        COMPATIBLE_HISTORY_REVISIONS["20261105_0036"]
        == NEW_TABLES | RECURRING_SEARCH_TABLES | RECURRING_PREPARATION_TABLES
    )
    assert (
        COMPATIBLE_HISTORY_REVISIONS["20261107_0037"]
        == SCHEDULED_APPLICATION_TABLES | RECURRING_SEARCH_TABLES | RECURRING_PREPARATION_TABLES
    )


@pytest.mark.parametrize("revision", ["20261105_0036", "20261107_0037"])
def test_historical_revision_requires_exactly_known_later_tables_absent(
    history: History, revision: str
) -> None:
    path = history[0]
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE alembic_version SET version_num=?", (revision,))
    with pytest.raises(RestoreHistoryError):
        inspect_history(path)
    with closing(sqlite3.connect(path)) as db, db:
        for table in COMPATIBLE_HISTORY_REVISIONS[revision]:
            db.execute(f'DROP TABLE "{table}"')
    before = path.read_bytes()
    snapshot = inspect_history(path)
    assert snapshot.revision == revision
    assert all(not snapshot.tables[table] for table in NEW_TABLES)
    admit(history)
    assert path.read_bytes() == before


@pytest.mark.parametrize("table", sorted(NEW_TABLES))
def test_current_revision_cannot_silently_omit_new_barrier_table(
    history: History, table: str
) -> None:
    with closing(sqlite3.connect(history[0])) as db, db:
        db.execute(f'DROP TABLE "{table}"')
    before = history[0].read_bytes()
    with pytest.raises(RestoreHistoryError):
        inspect_history(history[0])
    assert history[0].read_bytes() == before


def test_real0037_and0038_migrations_match_compiled_history_shape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "synthetic-submission-schedule-migration.sqlite"
    monkeypatch.setenv("JAP_DATABASE_URL", f"sqlite:///{path.as_posix()}")
    get_settings.cache_clear()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cipher = SensitiveDataCipher(StaticKeyProvider(b"s" * 32))
    try:
        for revision in ("20261105_0035", "20261105_0036", "20261107_0037", MODERN_REVISION):
            command.upgrade(config, revision)
            command.upgrade(config, revision)
            before = path.read_bytes()
            assert inspect_history(path).revision == revision
            require_preserved_history(
                path,
                None,
                cipher=cipher,
                documents=tmp_path / "documents",
                staged_documents=None,
            )
            assert path.read_bytes() == before
        for revision in ("20261107_0037", "20261105_0036"):
            command.downgrade(config, revision)
            assert inspect_history(path).revision == revision
        command.upgrade(config, MODERN_REVISION)
        assert inspect_history(path).revision == MODERN_REVISION
    finally:
        get_settings.cache_clear()
