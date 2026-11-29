"""Search-only provenance never restores execution authority or application ownership."""

import shutil
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from job_apply_pro.domain.search_execution import SearchExecutionRecord, SearchOpenCommand
from job_apply_pro.domain.search_policy import SearchPolicyReference
from job_apply_pro.services.search_execution import fingerprint
from job_apply_pro.storage.models import BrowserSessionRow
from job_apply_pro.storage.restore_history_policy import (
    EXACT_SETS,
    FINAL_SUBMISSION_TABLES,
    RECURRING_PREPARATION_TABLES,
    RECURRING_SEARCH_TABLES,
    ROOTS,
    SCHEDULED_APPLICATION_TABLES,
    SEARCH_EXECUTION_TABLES,
)
from job_apply_pro.storage.restore_history_repository import RestoreHistoryError, inspect_history
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository
from test_recurring_restore_history import history as history
from test_search_execution import captured, opened, setup
from test_search_policy import PROFILE, binding, policy
from test_search_policy_restore import History, admit


def seed(history: History, stage: str = "PREPARED") -> SearchExecutionRecord:
    path, _, cipher = history
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        service, browser = setup(SearchPolicyRepository(sessions))
        if stage == "PREPARED":
            view = service.preview_open(
                PROFILE,
                SearchOpenCommand(
                    reference=SearchPolicyReference(policy_id=policy().id, revision=1)
                ),
            )
        else:
            view = opened(service)
            if stage == "COMPLETED":
                view = captured(service, view)
        record = service.repository.get(PROFILE, view.id)
        if browser.session is not None:
            s = browser.session
            with sessions() as db:
                db.add(
                    BrowserSessionRow(
                        id=s.id,
                        workflow_id=s.workflow_id,
                        engine=s.engine.value,
                        profile_name=s.profile_name,
                        user_data_dir="synthetic-browser",
                        artifact_dir="synthetic-artifacts",
                        headless=True,
                        state=s.state.value,
                        current_url=s.current_url,
                        allowed_origins_json=list(s.allowed_origins),
                        last_observation_json=s.observation.model_dump(mode="json")
                        if s.observation
                        else None,
                        trace_path=None,
                        created_at=s.created_at,
                        updated_at=s.updated_at,
                    )
                )
                db.commit()
        assert service.repository.cipher.decrypt_json(
            service.repository._encode(record), context=f"search-execution:{record.id}:v1"
        ) == cipher.decrypt_json(
            service.repository._encode(record), context=f"search-execution:{record.id}:v1"
        )
        return record
    finally:
        engine.dispose()


@pytest.mark.parametrize("stage", ["PREPARED", "AWAITING_ACCOUNT", "COMPLETED"])
def test_search_history_without_fabricated_applications_is_preserved(
    history: History, stage: str
) -> None:
    seed(history, stage)
    snapshot = inspect_history(history[0])
    assert not snapshot.tables["applications"] and not snapshot.tables["jobs"]
    assert SEARCH_EXECUTION_TABLES <= EXACT_SETS and SEARCH_EXECUTION_TABLES <= ROOTS
    admit(history)


@pytest.mark.parametrize(
    "column,value",
    [
        ("revision", 99),
        ("state", "COMPLETED"),
        ("policy_revision", 99),
        ("workflow_id", "saved-search:foreign"),
        ("browser_session_id", str(UUID(int=99))),
        ("updated_at", "2000-01-01 00:00:00"),
        ("profile_id", str(UUID(int=98))),
    ],
)
def test_plaintext_headers_cannot_change_authenticated_search_scope(
    history: History, column: str, value: object
) -> None:
    seed(history)
    with closing(sqlite3.connect(history[0])) as db, db:
        db.execute(f'UPDATE candidate_search_executions SET "{column}"=?', (value,))
    with pytest.raises(RestoreHistoryError):
        admit(history)


@pytest.mark.parametrize(
    "change", ["missing_browser", "foreign_browser", "profile", "engine", "origins"]
)
def test_reserved_browser_identity_cannot_escape_search_scope(
    history: History, change: str
) -> None:
    seed(history, "AWAITING_ACCOUNT")
    with closing(sqlite3.connect(history[0])) as db, db:
        if change == "missing_browser":
            db.execute("DELETE FROM browser_sessions")
        else:
            column, value = {
                "foreign_browser": ("id", str(UUID(int=88))),
                "profile": ("profile_name", "foreign"),
                "engine": ("engine", "msedge"),
                "origins": ("allowed_origins_json", '["https://foreign.example"]'),
            }[change]
            db.execute(f'UPDATE browser_sessions SET "{column}"=?', (value,))
    with pytest.raises(RestoreHistoryError):
        admit(history)


def test_removed_search_admission_does_not_authorize_orphan_browser(history: History) -> None:
    seed(history, "AWAITING_ACCOUNT")
    with closing(sqlite3.connect(history[0])) as db, db:
        db.execute("DELETE FROM candidate_search_executions")
    with pytest.raises(RestoreHistoryError):
        admit(history)


def test_stale_search_state_cannot_overwrite_a_consumed_capture(history: History) -> None:
    seed(history)
    staged = history[0].with_name("old-search.sqlite")
    shutil.copyfile(history[0], staged)
    with closing(sqlite3.connect(staged)) as db, db:
        db.execute("DELETE FROM candidate_search_executions")
    with pytest.raises(RestoreHistoryError):
        admit(history, staged)


def test_expired_foreign_runtime_history_is_preserved_without_activation(history: History) -> None:
    record = seed(history)
    path, _, cipher = history
    before = datetime.now(UTC) - timedelta(days=30)
    expired = record.model_copy(
        update={
            "created_at": before,
            "updated_at": before,
            "expires_at": before + timedelta(minutes=5),
            "runtime_epoch": "z" * 43,
        }
    )
    expired = expired.model_copy(
        update={
            "open_review_fingerprint": fingerprint(
                {
                    "scope": expired.scope.model_dump(mode="json"),
                    "profile": expired.profile_fingerprint,
                    "expires_at": expired.expires_at.isoformat(),
                    "operation": "OPEN_EXACT_SAVED_SEARCH",
                }
            )
        }
    )
    envelope = cipher.encrypt_json(
        expired.model_dump(mode="json"), context=f"search-execution:{record.id}:v1"
    )
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "UPDATE candidate_search_executions SET encrypted_payload=?,created_at=?,updated_at=?",
            (
                envelope,
                before.replace(tzinfo=None).isoformat(" "),
                before.replace(tzinfo=None).isoformat(" "),
            ),
        )
    admit(history)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute(
            "SELECT state,encrypted_payload FROM candidate_search_executions"
        ).fetchone() == ("PREPARED", envelope)


def test0035_requires_new_search_table_absent(history: History) -> None:
    with closing(sqlite3.connect(history[0])) as db, db:
        db.execute("UPDATE alembic_version SET version_num='20261105_0035'")
    with pytest.raises(RestoreHistoryError):
        inspect_history(history[0])
    with closing(sqlite3.connect(history[0])) as db, db:
        for table in (
            SEARCH_EXECUTION_TABLES
            | FINAL_SUBMISSION_TABLES
            | SCHEDULED_APPLICATION_TABLES
            | RECURRING_SEARCH_TABLES
            | RECURRING_PREPARATION_TABLES
        ):
            db.execute(f'DROP TABLE "{table}"')
    assert inspect_history(history[0]).revision == "20261105_0035"
    admit(history)


def test_old_execution_keeps_original_account_after_policy_reassignment(history: History) -> None:
    record = seed(history, "COMPLETED")
    engine = create_engine(f"sqlite:///{history[0].as_posix()}")
    try:
        repo = SearchPolicyRepository(sessionmaker(bind=engine, expire_on_commit=False))
        next_binding = binding().model_copy(
            update={"id": UUID(int=44), "browser_profile_name": "next"}
        )
        repo.save_binding(next_binding, 0)
        repo.save_policy(
            record.scope.policy.policy.model_copy(update={"account_binding_id": next_binding.id}), 1
        )
    finally:
        engine.dispose()
    before = history[0].read_bytes()
    admit(history)
    assert history[0].read_bytes() == before


@pytest.mark.parametrize(
    "change", ["fingerprint", "future_policy", "future_account", "review_time", "result_time"]
)
def test_encrypted_search_provenance_corruption_is_rejected(history: History, change: str) -> None:
    record = seed(history, "COMPLETED")
    payload = record.model_dump(mode="json")
    if change == "fingerprint":
        payload["open_review_fingerprint"] = "0" * 64
    elif change == "future_policy":
        payload["scope"]["policy"]["revision"] = 99
    elif change == "future_account":
        payload["scope"]["account"]["revision"] = 99
    elif change == "review_time":
        payload["account_review"]["observed_at"] = "2000-01-01T00:00:00Z"
    else:
        payload["result"]["captured_at"] = "2100-01-01T00:00:00Z"
    envelope = history[2].encrypt_json(payload, context=f"search-execution:{record.id}:v1")
    with closing(sqlite3.connect(history[0])) as db, db:
        db.execute("UPDATE candidate_search_executions SET encrypted_payload=?", (envelope,))
    with pytest.raises(RestoreHistoryError):
        admit(history)


@pytest.mark.parametrize("effect", ["browser_action", "external_effect"])
def test_search_session_cannot_restore_generic_effect_authority(
    history: History, effect: str
) -> None:
    import time
    from dataclasses import replace

    from job_apply_pro.services.search_execution_restore_history import (
        validate_search_execution_history,
    )

    record = seed(history, "AWAITING_ACCOUNT")
    snapshot = inspect_history(history[0])
    tables = dict(snapshot.tables)
    if effect == "browser_action":
        tables["browser_actions"] = {
            ("unexpected",): {"session_id": str(record.scope.browser_session_id)}
        }
    else:
        tables["external_effect_operations"] = {
            ("unexpected",): {
                "subject_type": "browser_session",
                "subject_id": str(record.scope.browser_session_id),
            }
        }
    with pytest.raises(RestoreHistoryError):
        validate_search_execution_history(
            replace(snapshot, tables=tables),
            {str(record.id): record.model_dump(mode="json")},
            time.monotonic() + 5,
        )
