"""Synthetic application authority restore checks; no live browser, account or database."""

import shutil
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from typing import Literal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from job_apply_pro.config import get_settings
from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorityContext,
    ApplicationAuthorization,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.restore_history import require_preserved_history
from job_apply_pro.storage.application_authorization_context import (
    answer_pin,
    current_source_fingerprint,
    scope_fingerprints,
)
from job_apply_pro.storage.application_authorization_repository import (
    ApplicationAuthorizationConflictError,
    ApplicationAuthorizationRepository,
)
from job_apply_pro.storage.models import (
    ApplicationAnswerRow,
    ApplicationRow,
    BrowserSessionRow,
    CandidateProfileRow,
    DocumentVersionRow,
    JobDiscoverySnapshotRow,
    SupervisedPortalRunRow,
)
from job_apply_pro.storage.restore_history_policy import (
    APPLICATION_AUTHORITY_TABLES,
    EXACT_SETS,
    FINAL_SUBMISSION_TABLES,
    RECURRING_PREPARATION_TABLES,
    RECURRING_SEARCH_TABLES,
    ROOTS,
    SCHEDULED_APPLICATION_TABLES,
    SEARCH_EXECUTION_TABLES,
)
from job_apply_pro.storage.restore_history_repository import RestoreHistoryError, inspect_history
from test_application_authorization import plan, request
from test_forward_restore_history import _HistoryRestore
from test_forward_restore_history import history as history
from test_restore_history_portal_documents import _admit
from test_restore_history_portal_documents import graph as graph


def seed(
    graph: _HistoryRestore,
) -> tuple[ApplicationAuthorizationRepository, ApplicationAuthorization]:
    with graph.session() as session:
        app = session.scalar(select(ApplicationRow))
        answer = session.get(ApplicationAnswerRow, "answer-1")
        browser = session.get(BrowserSessionRow, "browser-1")
        assert app and answer and browser
        source = session.get(JobDiscoverySnapshotRow, app.job_id)
        version = session.get(DocumentVersionRow, app.selected_document_version_id)
        assert source and version
        browser.last_observation_json = dict(browser.last_observation_json or {}) | {
            "authority_context": {
                "browser_context_id": "a" * 43,
                "account_context_fingerprint": "b" * 64,
                "current_url_fingerprint": "c" * 64,
            }
        }
        session.commit()
        pins = (answer_pin(answer, graph.cipher),)
        readiness, evidence = scope_fingerprints(
            session, app.profile_id, app.id, app.job_id, pins, version.id
        )
        context = ApplicationAuthorityContext(
            application_id=app.id,
            profile_id=app.profile_id,
            workflow_id=app.workflow_id,
            job_id=app.job_id,
            run_id="run-1",
            browser_session_id="browser-1",
            portal="LINKEDIN",
            profile_name="synthetic",
            engine="chromium",
            origin="https://www.linkedin.com",
            browser_context_id="a" * 43,
            account_context_fingerprint="b" * 64,
            current_url_fingerprint="c" * 64,
            source_fingerprint=current_source_fingerprint(session, graph.cipher, app.job_id),
            readiness_fingerprint=readiness,
            evidence_fingerprint=evidence,
            document_version_id=version.id,
            document_sha256=version.sha256,
            answers=pins,
        )
    sessions = sessionmaker(
        create_engine(f"sqlite:///{graph.database.as_posix()}", poolclass=NullPool)
    )
    repository = ApplicationAuthorizationRepository(sessions, graph.cipher)
    return repository, repository.create(context, request(context), utc_now())


def rewrite(
    graph: _HistoryRestore,
    table: str,
    changes: dict[str, object],
    headers: dict[str, object] | None = None,
    *,
    revision: int | None = None,
) -> None:
    contexts = {
        "application_authorizations": "application-authority",
        "application_authorization_revisions": "application-authority-revision",
        "application_authorization_steps": "application-authority-step",
    }
    with closing(sqlite3.connect(graph.database)) as db, db:
        where = " WHERE revision=?" if revision is not None else ""
        rows = db.execute(
            f"SELECT id, encrypted_payload FROM {table}" + where,
            (revision,) if revision is not None else (),
        ).fetchall()
        assert rows
        for identity, encrypted in rows:
            context = f"{contexts[table]}:{identity}:v1"
            payload = graph.cipher.decrypt_json(encrypted, context=context)
            payload.update(changes)
            updates = dict(headers or {}) | {
                "encrypted_payload": graph.cipher.encrypt_json(payload, context=context)
            }
            fields = ", ".join(f"{key}=?" for key in updates)
            db.execute(f"UPDATE {table} SET {fields} WHERE id=?", (*updates.values(), identity))


@pytest.mark.parametrize("table", sorted(APPLICATION_AUTHORITY_TABLES))
def test_application_authority_tables_are_exact_restore_roots(table: str) -> None:
    assert table in ROOTS and table in EXACT_SETS


@pytest.mark.parametrize("state", ["ADMITTED", "DISPATCHING", "VERIFIED", "BLOCKED", "UNCERTAIN"])
@pytest.mark.parametrize("status", ["ACTIVE", "REVOKED", "COMPLETED"])
def test_complete_history_and_pending_effects_are_preserved_without_writes(
    graph: _HistoryRestore,
    state: Literal["ADMITTED", "DISPATCHING", "VERIFIED", "BLOCKED", "UNCERTAIN"],
    status: Literal["ACTIVE", "REVOKED", "COMPLETED"],
) -> None:
    repo, grant = seed(graph)
    receipt = repo.admit(grant.id, 1, grant.context, plan(grant.context), utc_now())
    if state != "ADMITTED":
        repo.claim(receipt.id, grant.context, utc_now())
    if state in {"VERIFIED", "BLOCKED", "UNCERTAIN"}:
        repo.finish(receipt.id, state, utc_now(), "1" * 64 if state == "VERIFIED" else None)
    if status != "ACTIVE":
        grant = repo.retire(grant.id, 1, status, utc_now())
    before = graph.database.read_bytes()
    _admit(graph)
    assert graph.database.read_bytes() == before
    assert repo.get(grant.id) == grant
    assert repo.list_steps(grant.id)[0].state == state
    if state in {"ADMITTED", "DISPATCHING", "UNCERTAIN"}:
        if status == "ACTIVE":
            repo.retire(grant.id, 1, "REVOKED", utc_now())
        newer = repo.create(grant.context, request(grant.context), utc_now())
        with pytest.raises(ApplicationAuthorizationConflictError):
            repo.admit(newer.id, 1, grant.context, plan(grant.context, "phone"), utc_now())


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE application_authorizations SET profile_id='missing'",
        "UPDATE application_authorizations SET application_id='missing'",
        "UPDATE application_authorizations SET run_id='missing'",
        "UPDATE application_authorizations SET browser_session_id='missing'",
        "UPDATE application_authorizations SET status='REVOKED'",
        "UPDATE application_authorizations SET review_fingerprint='wrong'",
        "UPDATE application_authorizations SET created_at='2099-01-01'",
        "UPDATE application_authorizations SET updated_at='2099-01-01'",
        "UPDATE application_authorizations SET expires_at='2099-01-01'",
        "UPDATE application_authorizations SET revision=999999999999999999",
        "DELETE FROM application_authorization_revisions",
        "UPDATE application_authorization_revisions SET status='REVOKED'",
        "UPDATE application_authorization_revisions SET created_at='2099-01-01'",
        "UPDATE application_authorization_revisions SET authorization_id='missing'",
        "UPDATE application_authorization_steps SET application_id='missing'",
        "UPDATE application_authorization_steps SET authorization_id='missing'",
        "UPDATE application_authorization_steps SET authorization_revision=2",
        "UPDATE application_authorization_steps SET operation_key='wrong'",
        "UPDATE application_authorization_steps SET state='VERIFIED'",
        "UPDATE application_authorization_steps SET created_at='2099-01-01'",
        "UPDATE application_authorization_steps SET updated_at='2099-01-01'",
        "UPDATE application_authorization_steps SET sequence=999999999999999999",
    ],
)
def test_header_or_dependency_corruption_is_rejected(
    graph: _HistoryRestore, statement: str
) -> None:
    repo, grant = seed(graph)
    repo.admit(grant.id, 1, grant.context, plan(grant.context), utc_now())
    _admit(graph)
    with closing(sqlite3.connect(graph.database)) as db, db:
        db.execute(statement)
    with pytest.raises(RestoreHistoryError):
        _admit(graph)


@pytest.mark.parametrize(
    "changes,headers",
    [
        ({"sequence": 2}, {"sequence": 2}),
        ({"sequence": 10**18}, {"sequence": 10**18}),
        ({"context_fingerprint": "0" * 64}, {}),
        ({"authorization_revision": 2}, {"authorization_revision": 2}),
        ({"result_fingerprint": "1" * 64}, {}),
        ({"state": "VERIFIED"}, {"state": "VERIFIED"}),
        ({"issued_at": "2026-01-01T00:00:00"}, {"created_at": "2026-01-01T00:00:00"}),
        ({"unknown_privilege": True}, {}),
    ],
)
def test_authenticated_receipt_inconsistency_is_rejected(
    graph: _HistoryRestore, changes: dict[str, object], headers: dict[str, object]
) -> None:
    repo, grant = seed(graph)
    repo.admit(grant.id, 1, grant.context, plan(grant.context), utc_now())
    rewrite(graph, "application_authorization_steps", changes, headers)
    with pytest.raises(RestoreHistoryError):
        _admit(graph)


@pytest.mark.parametrize("change", ["context", "request", "issued_at", "status", "revision"])
def test_full_revision_chain_cannot_change_immutable_authority(
    graph: _HistoryRestore, change: str
) -> None:
    repo, grant = seed(graph)
    repo.retire(grant.id, 1, "REVOKED", utc_now())
    changes: dict[str, object]
    headers: dict[str, object] = {}
    if change == "context":
        context = grant.context.model_copy(update={"current_url_fingerprint": "0" * 64})
        changes = {
            "context": context.model_dump(mode="json"),
            "request": request(context).model_dump(mode="json"),
        }
    elif change == "request":
        changes = {
            "request": grant.request.model_copy(update={"max_steps": 2}).model_dump(mode="json")
        }
    elif change == "issued_at":
        changes = {"issued_at": (grant.issued_at - timedelta(minutes=1)).isoformat()}
    elif change == "status":
        changes, headers = {"status": "ACTIVE"}, {"status": "ACTIVE"}
    else:
        changes, headers = {"revision": 10**18}, {"revision": 10**18}
    rewrite(graph, "application_authorization_revisions", changes, headers, revision=2)
    grant_headers = dict(headers)
    if change == "context":
        grant_headers["review_fingerprint"] = context.fingerprint
    if change == "issued_at":
        grant_headers["created_at"] = changes["issued_at"]
    rewrite(graph, "application_authorizations", changes, grant_headers)
    with pytest.raises(RestoreHistoryError):
        _admit(graph)


def test_historical_ineligible_account_and_answers_are_not_refreshed(
    graph: _HistoryRestore,
) -> None:
    repo, grant = seed(graph)
    repo.retire(grant.id, 1, "REVOKED", utc_now())
    with graph.session() as session:
        candidate = session.get(CandidateProfileRow, grant.context.profile_id)
        browser = session.get(BrowserSessionRow, grant.context.browser_session_id)
        run = session.get(SupervisedPortalRunRow, grant.context.run_id)
        answer = session.get(ApplicationAnswerRow, grant.context.answers[0].answer_id)
        assert candidate and browser and run and answer
        candidate.status = "ARCHIVED"
        browser.state, browser.last_observation_json = "STOPPED", None
        run.state = "STOPPED"
        answer.status, answer.reuse_permission = "DRAFTED", "PROFILE_ONLY"
        answer.revision += 1
        session.commit()
    before = graph.database.read_bytes()
    _admit(graph)
    assert graph.database.read_bytes() == before


@pytest.mark.parametrize("direction", ["older", "newer"])
def test_restore_cannot_revive_revoke_or_add_authority(
    graph: _HistoryRestore, direction: str
) -> None:
    repo, grant = seed(graph)
    staged = graph.root / "before-revocation.sqlite"
    shutil.copyfile(graph.database, staged)
    repo.retire(grant.id, 1, "REVOKED", utc_now())
    current, target = (graph.database, staged) if direction == "older" else (staged, graph.database)
    with pytest.raises(RestoreHistoryError):
        require_preserved_history(
            current,
            target,
            cipher=graph.cipher,
            documents=graph.documents,
            staged_documents=graph.documents,
        )


@pytest.mark.parametrize("table", sorted(APPLICATION_AUTHORITY_TABLES))
def test_authenticated_payloads_are_bound_to_exact_table_context(
    graph: _HistoryRestore, table: str
) -> None:
    repo, grant = seed(graph)
    repo.admit(grant.id, 1, grant.context, plan(grant.context), utc_now())
    with closing(sqlite3.connect(graph.database)) as db, db:
        identity = db.execute(f"SELECT id FROM {table}").fetchone()[0]
        value = graph.cipher.encrypt_json({"id": identity}, context=f"wrong:{identity}:v1")
        db.execute(f"UPDATE {table} SET encrypted_payload=?", (value,))
    with pytest.raises(RestoreHistoryError):
        _admit(graph)


def test_previous0034_requires_exactly_the_three_authority_tables_absent(
    graph: _HistoryRestore,
) -> None:
    with closing(sqlite3.connect(graph.database)) as db, db:
        db.execute("UPDATE alembic_version SET version_num='20261105_0034'")
    with pytest.raises(RestoreHistoryError):
        inspect_history(graph.database)
    with closing(sqlite3.connect(graph.database)) as db, db:
        for table in (
            APPLICATION_AUTHORITY_TABLES
            | SEARCH_EXECUTION_TABLES
            | FINAL_SUBMISSION_TABLES
            | SCHEDULED_APPLICATION_TABLES
            | RECURRING_SEARCH_TABLES
            | RECURRING_PREPARATION_TABLES
        ):
            db.execute(f'DROP TABLE "{table}"')
    snapshot = inspect_history(graph.database)
    assert all(not snapshot.tables[table] for table in APPLICATION_AUTHORITY_TABLES)
    _admit(graph)


def test_real0035_migration_matches_restore_schema_and_refuses_history_loss(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "authority-migration.sqlite"
    monkeypatch.setenv("JAP_DATABASE_URL", f"sqlite:///{path.as_posix()}")
    get_settings.cache_clear()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    try:
        command.upgrade(config, "20261105_0034")
        command.upgrade(config, "20261105_0035")
        command.upgrade(config, "20261105_0035")
        assert inspect_history(path).revision == "20261105_0035"
        command.downgrade(config, "20261105_0034")
        assert inspect_history(path).revision == "20261105_0034"
        command.upgrade(config, "20261105_0035")
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                """INSERT INTO application_authorizations
                (id, application_id, profile_id, run_id, browser_session_id, revision,
                 status, review_fingerprint, encrypted_payload, created_at, updated_at, expires_at)
                VALUES ('grant','app','profile','run','browser',1,'ACTIVE',?,'ciphertext',
                        '2026-11-05','2026-11-05','2026-11-06')""",
                ("a" * 64,),
            )
        with pytest.raises(RuntimeError, match="history must be preserved"):
            command.downgrade(config, "20261105_0034")
        with closing(sqlite3.connect(path)) as db:
            assert db.execute(
                "SELECT encrypted_payload FROM application_authorizations"
            ).fetchone() == ("ciphertext",)
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize(
    "field", ["job_id", "workflow_id", "document_sha256", "destination_binding_id"]
)
def test_authenticated_scope_must_close_over_immutable_dependencies(
    graph: _HistoryRestore, field: str
) -> None:
    _, grant = seed(graph)
    changes: dict[str, object] = {field: "0" * 64 if field == "document_sha256" else "missing"}
    if field == "destination_binding_id":
        changes["destination_binding_revision"] = 1
    context = grant.context.model_copy(update=changes)
    payload: dict[str, object] = {
        "context": context.model_dump(mode="json"),
        "request": grant.request.model_copy(
            update={"expected_context_fingerprint": context.fingerprint}
        ).model_dump(mode="json"),
    }
    rewrite(
        graph, "application_authorizations", payload, {"review_fingerprint": context.fingerprint}
    )
    rewrite(graph, "application_authorization_revisions", payload)
    with pytest.raises(RestoreHistoryError):
        _admit(graph)


def test_expired_authority_is_authenticated_without_refresh_or_revocation(
    graph: _HistoryRestore,
) -> None:
    repo, grant = seed(graph)
    old = utc_now() - timedelta(days=10)
    changes: dict[str, object] = {
        "issued_at": old.isoformat(),
        "updated_at": old.isoformat(),
        "request": grant.request.model_copy(
            update={"expires_at": old + timedelta(hours=1)}
        ).model_dump(mode="json"),
    }
    rewrite(
        graph,
        "application_authorizations",
        changes,
        {
            "created_at": old.isoformat(),
            "updated_at": old.isoformat(),
            "expires_at": (old + timedelta(hours=1)).isoformat(),
        },
    )
    rewrite(graph, "application_authorization_revisions", changes, {"created_at": old.isoformat()})
    before = graph.database.read_bytes()
    _admit(graph)
    assert graph.database.read_bytes() == before
    assert repo.get(grant.id).status == "ACTIVE"


def test_verified_step_chain_and_exact_document_and_navigation_are_preserved(
    graph: _HistoryRestore,
) -> None:
    repo, grant = seed(graph)
    for effect in (
        plan(grant.context),
        plan(
            grant.context,
            "resume",
            action="DOCUMENT_UPLOAD",
            answer_id=None,
            answer_revision=None,
            answer_fingerprint=None,
            binding_fingerprint=None,
            document_version_id=grant.context.document_version_id,
            document_sha256=grant.context.document_sha256,
        ),
        plan(
            grant.context,
            "next",
            action="NAVIGATE",
            answer_id=None,
            answer_revision=None,
            answer_fingerprint=None,
            binding_fingerprint=None,
        ),
    ):
        receipt = repo.admit(grant.id, 1, grant.context, effect, utc_now())
        repo.claim(receipt.id, grant.context, utc_now())
        repo.finish(receipt.id, "VERIFIED", utc_now(), "1" * 64)
    before = graph.database.read_bytes()
    _admit(graph)
    assert graph.database.read_bytes() == before
    assert [step.sequence for step in repo.list_steps(grant.id)] == [1, 2, 3]


@pytest.mark.parametrize("change", ["operation", "barrier", "answer", "budget"])
def test_replay_and_authorized_effect_bounds_survive_authenticated_payloads(
    graph: _HistoryRestore, change: str
) -> None:
    repo, grant = seed(graph)
    first_plan = plan(grant.context)
    first = repo.admit(grant.id, 1, grant.context, first_plan, utc_now())
    repo.claim(first.id, grant.context, utc_now())
    repo.finish(first.id, "VERIFIED", utc_now(), "1" * 64)
    if change == "budget":
        second_grant = grant
    else:
        repo.retire(grant.id, 1, "REVOKED", utc_now())
        second_grant = repo.create(grant.context, request(grant.context), utc_now())
    second = repo.admit(second_grant.id, 1, grant.context, plan(grant.context, "phone"), utc_now())
    with closing(sqlite3.connect(graph.database)) as db, db:
        if change == "budget":
            pass
        else:
            row_id = first.id if change == "barrier" else second.id
            envelope = db.execute(
                "SELECT encrypted_payload FROM application_authorization_steps WHERE id=?",
                (row_id,),
            ).fetchone()[0]
            context = f"application-authority-step:{row_id}:v1"
            payload = graph.cipher.decrypt_json(envelope, context=context)
            if change == "barrier":
                payload.update(state="UNCERTAIN", result_fingerprint=None)
                db.execute(
                    "UPDATE application_authorization_steps SET state='UNCERTAIN' WHERE id=?",
                    (row_id,),
                )
            elif change == "operation":
                payload["plan"] = first_plan.model_dump(mode="json")
                db.execute(
                    "UPDATE application_authorization_steps SET operation_key=? WHERE id=?",
                    (first_plan.operation_key, row_id),
                )
            else:
                plan_payload = payload["plan"]
                assert isinstance(plan_payload, dict)
                plan_payload["answer_fingerprint"] = "0" * 64
            db.execute(
                "UPDATE application_authorization_steps SET encrypted_payload=? WHERE id=?",
                (graph.cipher.encrypt_json(payload, context=context), row_id),
            )
    if change == "budget":
        changes: dict[str, object] = {
            "request": grant.request.model_copy(update={"max_steps": 1}).model_dump(mode="json")
        }
        rewrite(graph, "application_authorizations", changes)
        rewrite(graph, "application_authorization_revisions", changes)
    with pytest.raises(RestoreHistoryError):
        _admit(graph)
