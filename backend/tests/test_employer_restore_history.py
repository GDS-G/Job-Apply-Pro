"""Synthetic authenticated employer history, no live accounts or browser effects."""

import json
import shutil
import sqlite3
from contextlib import closing
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from job_apply_pro.browser.native_application_operations import build_navigation_action
from job_apply_pro.browser.operation_permits import action_fingerprint
from job_apply_pro.domain.browser import BrowserPrivateContext, BrowserSessionRecord
from job_apply_pro.domain.employer_handoff import (
    EmployerBindingContinuation,
    EmployerDestinationBinding,
    EmployerHandoffAdmission,
    EmployerSourceContext,
)
from job_apply_pro.domain.external_effects import ExternalEffectKind, ExternalEffectStatus
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.external_effects import ExternalEffectService
from job_apply_pro.services.restore_history import require_preserved_history
from job_apply_pro.storage.employer_handoff_repository import EmployerHandoffRepository
from job_apply_pro.storage.external_effect_repository import ExternalEffectRepository
from job_apply_pro.storage.models import (
    ApplicationRow,
    BrowserActionRow,
    DocumentVersionRow,
    EmployerDestinationBindingRevisionRow,
    EmployerDestinationBindingRow,
    SupervisedPortalRunRow,
)
from job_apply_pro.storage.restore_history_policy import (
    APPLICATION_AUTHORITY_TABLES,
    EMPLOYER_HANDOFF_TABLES,
    EXACT_SETS,
    FINAL_SUBMISSION_TABLES,
    RECURRING_PREPARATION_TABLES,
    RECURRING_SEARCH_TABLES,
    ROOTS,
    SCHEDULED_APPLICATION_TABLES,
    SEARCH_EXECUTION_TABLES,
    SEARCH_POLICY_TABLES,
)
from job_apply_pro.storage.restore_history_repository import RestoreHistoryError, inspect_history
from test_application_routing import field, next_button, observation
from test_forward_restore_history import _HistoryRestore
from test_forward_restore_history import history as history
from test_restore_history_portal_documents import _admit
from test_restore_history_portal_documents import graph as graph


def seed(graph: _HistoryRestore) -> EmployerDestinationBinding:
    now = utc_now()
    with graph.session() as session:
        app = session.scalar(select(ApplicationRow))
        version = session.scalar(select(DocumentVersionRow))
        assert app is not None and version is not None
        data = dict(
            application_id=app.id,
            job_id=app.job_id,
            profile_id=app.profile_id,
            workflow_id=app.workflow_id,
            source_run_id="run-1",
            source_session_id="browser-1",
            source_fingerprint="a" * 64,
            readiness_fingerprint="b" * 64,
            claims_fingerprint="c" * 64,
            document_version_id=version.id,
            document_sha256=version.sha256,
        )
        if "source_workflow_id" in EmployerSourceContext.model_fields:
            data["source_workflow_id"] = app.workflow_id
        admission = EmployerHandoffAdmission.model_validate(
            dict(
                id="employer-admission",
                context=data,
                target=dict(
                    reference="r" * 43,
                    origin="https://careers.example.com",
                    display_url="https://careers.example.com/apply",
                    fingerprint="d" * 64,
                    source_sequence=1,
                ),
                control_key="apply",
                source_page_fingerprint="page",
                target_profile_name="private-target",
                review_fingerprint="e" * 64,
                state="PREPARED",
                created_at=now,
                updated_at=now,
                expires_at=now + timedelta(minutes=5),
            )
        )
        record = BrowserSessionRecord.model_validate(
            dict(
                id="employer-browser",
                workflow_id=app.workflow_id,
                engine="chromium",
                profile_name="private-target",
                state="STARTING",
                current_url=admission.target.display_url,
                allowed_origins=[admission.target.origin],
                observation=None,
                action_count=0,
                created_at=now,
                updated_at=now,
                user_data_dir=str(graph.root / "private-browser"),
                artifact_dir=str(graph.root / "private-artifacts"),
                headless=True,
            )
        )
        repo = EmployerHandoffRepository(session, graph.cipher)
        repo.add_admission(admission)
        repo.reserve_target(admission.id, record)
        repo.finish_admission(admission.id, launched=True)
        session.add(
            SupervisedPortalRunRow(
                id="employer-run",
                portal="GREENHOUSE",
                workflow_id=app.workflow_id,
                browser_session_id=record.id,
                state="AWAITING_USER",
                current_url=record.current_url,
                allowed_origins_json=record.allowed_origins,
                page_fingerprint="target-page",
                current_match_json=None,
                disposition="USER_ACTION_REQUIRED",
                intervention_reasons_json=["USER_TAKEOVER"],
                trace_path=None,
                created_at=now,
                updated_at=now,
            )
        )
        session.commit()
        binding = EmployerDestinationBinding.model_validate(
            dict(
                id="employer-binding",
                revision=1,
                status="PREPARED",
                admission_id=admission.id,
                context=data,
                run_id="employer-run",
                browser_session_id=record.id,
                destination_origin=admission.target.origin,
                destination_url_fingerprint="1" * 64,
                destination_target_fingerprint=admission.target.fingerprint,
                identity=dict(
                    evidence_kind="EXPLICIT_REVIEW",
                    employer="Example",
                    title="Engineer",
                    job_identifier="fixture42",
                    evidence_fingerprint="2" * 64,
                ),
                account_context_fingerprint="3" * 64,
                browser_context_id="x" * 43,
                observation_sequence=1,
                page_fingerprint="target-page",
                review_fingerprint="4" * 64,
                created_at=now,
                updated_at=now,
            )
        )
        repo.save_binding(binding, expected_revision=None)
        binding = binding.model_copy(
            update={"revision": 2, "status": "ACTIVE", "updated_at": now + timedelta(seconds=1)}
        )
        repo.save_binding(binding, expected_revision=1)
        return binding


@pytest.mark.parametrize("table", sorted(EMPLOYER_HANDOFF_TABLES))
def test_employer_authority_is_exact_restore_root(table: str) -> None:
    assert table in EXACT_SETS and table in ROOTS


def test_complete_encrypted_employer_history_remains_read_only(graph: _HistoryRestore) -> None:
    seed(graph)
    before = graph.database.read_bytes()
    _admit(graph)
    assert graph.database.read_bytes() == before


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE employer_target_sessions SET private_navigation=0",
        "UPDATE employer_target_sessions SET requires_destination_binding=0",
        "UPDATE employer_target_sessions SET recovery_policy='resume'",
        "DELETE FROM employer_target_sessions",
        "UPDATE employer_handoff_admissions SET state='PREPARED'",
        "UPDATE employer_handoff_admissions SET expires_at='2099-01-01 00:00:00'",
        "UPDATE employer_destination_bindings SET status='REVOKED'",
        "DELETE FROM employer_destination_binding_revisions WHERE revision=1",
        "DELETE FROM employer_destination_binding_revisions WHERE revision=2",
        "UPDATE browser_sessions SET allowed_origins_json='[]' WHERE id='employer-browser'",
        "UPDATE browser_sessions SET profile_name='other' WHERE id='employer-browser'",
        "UPDATE employer_destination_binding_revisions SET created_at='2099-01-01 00:00:00'",
    ],
)
def test_employer_headers_guards_and_complete_history_are_required(
    graph: _HistoryRestore,
    statement: str,
) -> None:
    seed(graph)
    _admit(graph)
    with closing(sqlite3.connect(graph.database)) as db, db:
        db.execute(statement)
    with pytest.raises(RestoreHistoryError):
        _admit(graph)


@pytest.mark.parametrize(
    "change",
    [
        "source_session",
        "document_hash",
        "job",
        "origin",
        "target_fingerprint",
        "unknown_field",
        "missing_history",
    ],
)
def test_authenticated_but_inconsistent_authority_is_rejected(
    graph: _HistoryRestore,
    change: str,
) -> None:
    seed(graph)
    with graph.session() as session:
        row = session.get(EmployerDestinationBindingRow, "employer-binding")
        revision = session.scalar(
            select(EmployerDestinationBindingRevisionRow).where(
                EmployerDestinationBindingRevisionRow.revision == 2
            )
        )
        assert row is not None and revision is not None
        payload = graph.cipher.decrypt_json(
            row.encrypted_payload, context=f"employer-binding:{row.id}:v1"
        )
        context = payload["context"]
        assert isinstance(context, dict)
        if change == "source_session":
            context["source_session_id"] = "employer-browser"
        elif change == "document_hash":
            context["document_sha256"] = "0" * 64
        elif change == "job":
            context["job_id"] = "other"
        elif change == "origin":
            payload["destination_origin"] = "https://other.example.com"
        elif change == "target_fingerprint":
            payload["destination_target_fingerprint"] = "0" * 64
        elif change == "unknown_field":
            payload["grant_everything"] = True
        else:
            payload["revision"] = row.revision = revision.revision = 4
        row.encrypted_payload = graph.cipher.encrypt_json(
            payload, context=f"employer-binding:{row.id}:v1"
        )
        revision.encrypted_payload = graph.cipher.encrypt_json(
            payload, context=f"employer-binding-revision:{revision.id}:v1"
        )
        session.commit()
    with pytest.raises(RestoreHistoryError):
        _admit(graph)


def test_restore_cannot_revive_binding_after_revocation(graph: _HistoryRestore) -> None:
    binding = seed(graph)
    staged = graph.root / "before-revocation.sqlite"
    shutil.copyfile(graph.database, staged)
    with graph.session() as session:
        repo = EmployerHandoffRepository(session, graph.cipher)
        repo.save_binding(
            binding.model_copy(
                update={
                    "revision": 3,
                    "status": "REVOKED",
                    "updated_at": binding.updated_at + timedelta(seconds=1),
                }
            ),
            expected_revision=2,
        )
    _admit(graph)
    for current, older in ((graph.database, staged), (staged, graph.database)):
        with pytest.raises(RestoreHistoryError):
            require_preserved_history(
                current,
                older,
                cipher=graph.cipher,
                documents=graph.documents,
                staged_documents=graph.documents,
            )


def test_previous0032_is_supported_only_without_employer_tables(graph: _HistoryRestore) -> None:
    with closing(sqlite3.connect(graph.database)) as db, db:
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
        db.execute("UPDATE alembic_version SET version_num='20261105_0032'")
    snapshot = inspect_history(graph.database)
    assert all(not snapshot.tables[name] for name in EMPLOYER_HANDOFF_TABLES)
    _admit(graph)


def seed_continuation(graph: _HistoryRestore) -> EmployerDestinationBinding:
    before = seed(graph)
    at = before.updated_at + timedelta(seconds=1)
    start = observation(
        url="https://careers.example.com/apply",
        page_type="APPLICATION_FORM",
        controls=[field(required=False), next_button()],
    ).model_copy(update={"page_fingerprint": "filled-page", "observed_at": at})
    action = build_navigation_action(start, "next")
    after = observation(
        url="https://careers.example.com/apply/questions",
        page_type="QUESTIONNAIRE",
        controls=[field(label="Preferred schedule", required=False), next_button()],
    ).model_copy(
        update={
            "sequence": 2,
            "page_fingerprint": "questions-page",
            "observed_at": at + timedelta(seconds=1),
            "private_context": BrowserPrivateContext(
                browser_context_id=before.browser_context_id,
                account_context_fingerprint=before.account_context_fingerprint,
                target_fingerprint=before.destination_target_fingerprint,
                current_url_fingerprint="f" * 64,
            ),
        }
    )
    sessions = sessionmaker(
        create_engine(f"sqlite:///{graph.database.as_posix()}", poolclass=NullPool)
    )
    effects = ExternalEffectService(ExternalEffectRepository(sessions), graph.cipher)
    operation = effects.admit(
        effect_key="fixture-next",
        kind=ExternalEffectKind.BROWSER_ACTION,
        subject_type="browser_session",
        subject_id=before.browser_session_id,
        actor="browser-runtime",
        request=action.model_dump(mode="json"),
        now=at,
    ).operation
    attempt = effects.prepare_attempt(
        operation.id,
        provider="playwright",
        target_code="CLICK",
        request=action.model_dump(mode="json"),
        now=at,
    )
    effects.begin_dispatch(operation.id, attempt.id, now=at)
    with graph.session() as session:
        session.add(
            BrowserActionRow(
                id=attempt.id,
                session_id=before.browser_session_id,
                sequence=1,
                action_json=action.model_dump(mode="json"),
                verified=True,
                attempts=1,
                observation_json=after.model_dump(mode="json"),
                error=None,
                created_at=at + timedelta(seconds=2),
            )
        )
        session.commit()
    effects.finish(
        operation.id,
        attempt.id,
        status=ExternalEffectStatus.CONFIRMED,
        result_reference=f"browser-action:{attempt.id}",
        result={"verified": True, "page_fingerprint": after.page_fingerprint},
        now=at + timedelta(seconds=3),
    )
    updated = before.model_copy(
        update={
            "revision": 3,
            "destination_url_fingerprint": "f" * 64,
            "page_fingerprint": after.page_fingerprint,
            "observation_sequence": 3,
            "updated_at": at + timedelta(seconds=4),
            "continuation": EmployerBindingContinuation(
                prior_revision=2,
                browser_action_id=attempt.id,
                action_fingerprint=action_fingerprint(action),
                from_url_fingerprint=before.destination_url_fingerprint,
                from_page_fingerprint=start.page_fingerprint,
            ),
        }
    )
    with graph.session() as session:
        EmployerHandoffRepository(session, graph.cipher).save_binding(updated, expected_revision=2)
    return updated


@pytest.mark.parametrize("revoked", [False, True])
def test_exact_native_next_history_and_unchanged_revocation_are_preserved(
    graph: _HistoryRestore, revoked: bool
) -> None:
    binding = seed_continuation(graph)
    if revoked:
        with graph.session() as session:
            EmployerHandoffRepository(session, graph.cipher).save_binding(
                binding.model_copy(
                    update={
                        "revision": 4,
                        "status": "REVOKED",
                        "updated_at": binding.updated_at + timedelta(seconds=1),
                    }
                ),
                expected_revision=3,
            )
    before = graph.database.read_bytes()
    _admit(graph)
    assert graph.database.read_bytes() == before


@pytest.mark.parametrize(
    "change",
    [
        "prior_revision",
        "future_revision",
        "from_url_fingerprint",
        "from_page_fingerprint",
        "browser_action_id",
        "action_fingerprint",
        "changed_identity",
        "changed_page",
        "revoked_change",
    ],
)
def test_authenticated_continuation_requires_exact_historical_proof(
    graph: _HistoryRestore, change: str
) -> None:
    binding = seed_continuation(graph)
    if change == "revoked_change":
        with graph.session() as session:
            EmployerHandoffRepository(session, graph.cipher).save_binding(
                binding.model_copy(
                    update={
                        "revision": 4,
                        "status": "REVOKED",
                        "destination_url_fingerprint": "0" * 64,
                        "updated_at": binding.updated_at + timedelta(seconds=1),
                    }
                ),
                expected_revision=3,
            )
    else:
        with graph.session() as session:
            head = session.get(EmployerDestinationBindingRow, binding.id)
            revision = session.scalar(
                select(EmployerDestinationBindingRevisionRow).where(
                    EmployerDestinationBindingRevisionRow.binding_id == binding.id,
                    EmployerDestinationBindingRevisionRow.revision == 3,
                )
            )
            assert head and revision
            payload = binding.model_dump(mode="json")
            if change == "changed_identity":
                payload["identity"]["employer"] = "Different employer"
            elif change == "changed_page":
                payload["page_fingerprint"] = "different-page"
            else:
                payload["continuation"][
                    "prior_revision" if change == "future_revision" else change
                ] = (
                    1
                    if change == "prior_revision"
                    else 10**18
                    if change == "future_revision"
                    else "0" * 64
                    if change in {"action_fingerprint", "from_url_fingerprint"}
                    else "missing"
                )
            head.encrypted_payload = graph.cipher.encrypt_json(
                payload, context=f"employer-binding:{head.id}:v1"
            )
            revision.encrypted_payload = graph.cipher.encrypt_json(
                payload, context=f"employer-binding-revision:{revision.id}:v1"
            )
            session.commit()
    with pytest.raises(RestoreHistoryError):
        _admit(graph)


@pytest.mark.parametrize(
    "change",
    [
        "missing_action",
        "unverified",
        "error",
        "session",
        "account",
        "url",
        "page",
        "missing_ledger",
        "result_fingerprint",
        "source_page",
        "action_kind",
        "chronology",
    ],
)
def test_native_continuation_cannot_use_missing_or_changed_effect_evidence(
    graph: _HistoryRestore, change: str
) -> None:
    binding = seed_continuation(graph)
    assert binding.continuation
    identity = binding.continuation.browser_action_id
    with closing(sqlite3.connect(graph.database)) as db, db:
        if change == "missing_action":
            db.execute("DELETE FROM browser_actions WHERE id=?", (identity,))
        elif change == "missing_ledger":
            db.execute("DELETE FROM external_effect_attempts WHERE id=?", (identity,))
        elif change == "result_fingerprint":
            db.execute(
                "UPDATE external_effect_attempts SET result_fingerprint=? WHERE id=?",
                ("0" * 64, identity),
            )
            db.execute(
                "UPDATE external_effect_operations SET result_fingerprint=? WHERE subject_id=?",
                ("0" * 64, binding.browser_session_id),
            )
        elif change in {"unverified", "error", "session", "chronology"}:
            column, value = {
                "unverified": ("verified", 0),
                "error": ("error", "failed"),
                "session": ("session_id", "browser-1"),
                "chronology": ("created_at", "2000-01-01"),
            }[change]
            db.execute(f"UPDATE browser_actions SET {column}=? WHERE id=?", (value, identity))
        else:
            column = (
                "action_json" if change in {"source_page", "action_kind"} else "observation_json"
            )
            payload = json.loads(
                db.execute(
                    f"SELECT {column} FROM browser_actions WHERE id=?", (identity,)
                ).fetchone()[0]
            )
            if change == "action_kind":
                payload["kind"] = "FILL"
            elif change == "source_page":
                proof = json.loads(payload["verification"]["value"])
                proof["source_page_fingerprint"] = "wrong-page"
                payload["verification"]["value"] = json.dumps(proof)
            elif change == "page":
                payload["page_fingerprint"] = "wrong-page"
            else:
                payload["private_context"][
                    "account_context_fingerprint"
                    if change == "account"
                    else "current_url_fingerprint"
                ] = "0" * 64
            db.execute(
                f"UPDATE browser_actions SET {column}=? WHERE id=?", (json.dumps(payload), identity)
            )
    with pytest.raises(RestoreHistoryError):
        _admit(graph)
