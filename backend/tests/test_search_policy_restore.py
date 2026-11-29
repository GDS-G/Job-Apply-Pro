"""Saved search configuration remains scoped, revisioned and immutable on restore."""

import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from job_apply_pro.domain.search_policy import SearchPolicyReference
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.services.restore_history import require_preserved_history
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowRepository
from job_apply_pro.storage.restore_history_policy import (
    APPLICATION_AUTHORITY_TABLES,
    EXACT_SETS,
    FINAL_SUBMISSION_TABLES,
    RECURRING_PREPARATION_TABLES,
    RECURRING_SEARCH_TABLES,
    ROOTS,
    SCHEDULED_APPLICATION_TABLES,
    SEARCH_EXECUTION_TABLES,
    SEARCH_POLICY_TABLES,
)
from job_apply_pro.storage.restore_history_repository import (
    RestoreHistoryError,
    inspect_history,
    require_relational_closure,
)
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository
from test_recurring_restore_history import history as history
from test_recurring_restore_history import policy as schedule
from test_search_policy import binding, policy

History = tuple[Path, RecurringWorkflowRepository, SensitiveDataCipher]


def seed(history: History) -> None:
    path, recurring, _ = history
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    try:
        repo = SearchPolicyRepository(sessionmaker(bind=engine, expire_on_commit=False))
        repo.save_binding(binding(), 0)
        repo.save_policy(policy(), 0)
        recurring.save_schedule(
            schedule().model_copy(
                update={
                    "search_policies": (SearchPolicyReference(policy_id=policy().id, revision=1),)
                }
            ),
            expected_revision=0,
        )
    finally:
        engine.dispose()


def admit(history: History, staged: Path | None = None) -> None:
    path, _, cipher = history
    require_preserved_history(
        path, staged, cipher=cipher, documents=path.parent / "documents", staged_documents=None
    )


@pytest.mark.parametrize("table", sorted(SEARCH_POLICY_TABLES))
def test_search_configuration_is_exact_preserved_authority(table: str) -> None:
    assert table in ROOTS and table in EXACT_SETS


def test_complete_search_configuration_and_schedule_pin_are_admitted(history: History) -> None:
    seed(history)
    before = history[0].read_bytes()
    admit(history)
    assert history[0].read_bytes() == before


@pytest.mark.parametrize(
    "change",
    [
        "binding_id",
        "binding_profile",
        "binding_revision",
        "policy_id",
        "policy_profile",
        "policy_account",
        "future_account_revision",
        "future_schedule_revision",
        "missing_policy",
    ],
)
def test_search_configuration_header_and_scope_corruption_is_rejected(
    history: History, change: str
) -> None:
    seed(history)
    path = history[0]
    with closing(sqlite3.connect(path)) as db, db:
        if change == "missing_policy":
            db.execute("DELETE FROM candidate_search_policies")
        elif change == "binding_revision":
            db.execute("UPDATE provider_account_bindings SET revision=0")
        else:
            table, field = (
                ("provider_account_bindings", "binding_json")
                if change.startswith("binding")
                else ("recurring_workflow_schedules", "policy_json")
                if change == "future_schedule_revision"
                else ("candidate_search_policies", "policy_json")
            )
            payload = json.loads(db.execute(f"SELECT {field} FROM {table}").fetchone()[0])
            if change == "future_schedule_revision":
                payload["search_policies"][0]["revision"] = 99
            elif change == "future_account_revision":
                payload["account_binding_revision"] = 99
            else:
                payload[
                    {
                        "binding_id": "id",
                        "binding_profile": "profile_id",
                        "policy_id": "id",
                        "policy_profile": "profile_id",
                        "policy_account": "account_binding_id",
                    }[change]
                ] = "00000000-0000-0000-0000-000000000099"
            db.execute(f"UPDATE {table} SET {field}=?", (json.dumps(payload),))
    with pytest.raises(RestoreHistoryError):
        admit(history)


def test_stale_pins_remain_history_but_cannot_restore_over_new_settings(history: History) -> None:
    seed(history)
    path = history[0]
    staged = path.with_name("before-disable.sqlite")
    shutil.copyfile(path, staged)
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    try:
        repo = SearchPolicyRepository(sessionmaker(bind=engine, expire_on_commit=False))
        repo.save_binding(binding().model_copy(update={"enabled": False}), 1)
        repo.save_policy(
            policy().model_copy(update={"account_binding_revision": 2, "enabled": False}), 1
        )
    finally:
        engine.dispose()
    require_relational_closure(inspect_history(path))
    admit(history)
    with pytest.raises(RestoreHistoryError):
        admit(history, staged)


def test_previous0033_is_inspectable_only_without_search_tables(history: History) -> None:
    path = history[0]
    with closing(sqlite3.connect(path)) as db, db:
        for table in (
            SEARCH_POLICY_TABLES
            | APPLICATION_AUTHORITY_TABLES
            | SEARCH_EXECUTION_TABLES
            | FINAL_SUBMISSION_TABLES
            | SCHEDULED_APPLICATION_TABLES
            | RECURRING_SEARCH_TABLES
            | RECURRING_PREPARATION_TABLES
        ):
            db.execute(f'DROP TABLE "{table}"')
        db.execute("UPDATE alembic_version SET version_num='20261105_0033'")
    snapshot = inspect_history(path)
    require_relational_closure(snapshot)
    assert snapshot.revision == "20261105_0033"
    assert all(not snapshot.tables[t] for t in SEARCH_POLICY_TABLES)
