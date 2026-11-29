"""Standing discovery receipts cannot be erased or revived by restoring history."""

import json
import time
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config

from job_apply_pro.config import get_settings
from job_apply_pro.domain.recurring_search import RecurringSearchGrant
from job_apply_pro.services.recurring_search import RecurringSearchService
from job_apply_pro.services.recurring_search_restore_history import (
    validate_recurring_search_history,
)
from job_apply_pro.services.restore_history import ENCRYPTED
from job_apply_pro.storage.restore_history_policy import (
    COMPATIBLE_HISTORY_REVISIONS,
    EXACT_SETS,
    MODERN_REVISION,
    RECURRING_PREPARATION_TABLES,
    RECURRING_SEARCH_TABLES,
    ROOTS,
)
from job_apply_pro.storage.restore_history_repository import (
    HistorySnapshot,
    RestoreHistoryError,
    inspect_history,
)
from test_recurring_search import approve, due
from test_recurring_search import configured as configured
from test_search_execution import Browser
from test_search_policy import PROFILE
from test_search_policy import repository as repository


def test_recurring_search_schema_is_exact_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert RECURRING_SEARCH_TABLES <= ROOTS & EXACT_SETS
    assert (
        COMPATIBLE_HISTORY_REVISIONS["20261107_0038"]
        == RECURRING_SEARCH_TABLES | RECURRING_PREPARATION_TABLES
    )
    for table, context in (
        ("recurring_search_grants", "recurring-search-grant"),
        ("recurring_search_occurrences", "recurring-search-occurrence"),
    ):
        assert ENCRYPTED[table] == {"encrypted_payload": (context + ":{id}:v1", True)}
    path = tmp_path / "synthetic-recurring-search.sqlite"
    monkeypatch.setenv("JAP_DATABASE_URL", f"sqlite:///{path.as_posix()}")
    get_settings.cache_clear()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    try:
        for revision in ("20261107_0038", MODERN_REVISION):
            command.upgrade(config, revision)
            command.upgrade(config, revision)
            before = path.read_bytes()
            assert inspect_history(path).revision == revision
            assert path.read_bytes() == before
        command.downgrade(config, "20261107_0038")
        assert inspect_history(path).revision == "20261107_0038"
        command.upgrade(config, MODERN_REVISION)
        assert inspect_history(path).revision == MODERN_REVISION
    finally:
        get_settings.cache_clear()


def evidence(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
) -> tuple[HistorySnapshot, dict[tuple[str, str], dict[str, object]], dict[str, dict[str, object]]]:
    service, _, preview = configured
    grant = approve(service, preview)
    due()
    occurrence = service.tick()[0]
    assert occurrence.state == "COMPLETED"
    source = service.repository.get(PROFILE, grant.source_execution_id)
    tables: dict[str, Any] = {
        "recurring_search_grants": {
            (str(grant.id),): {
                "id": str(grant.id),
                "profile_id": str(grant.profile_id),
                "revision": grant.revision,
                "state": grant.state,
            }
        },
        "recurring_search_occurrences": {
            (occurrence.id,): {
                "id": occurrence.id,
                "grant_id": str(grant.id),
                "profile_id": str(grant.profile_id),
                "state": occurrence.state,
            }
        },
        "browser_sessions": {
            (str(occurrence.scope.browser_session_id),): {
                "id": str(occurrence.scope.browser_session_id),
                "workflow_id": occurrence.scope.workflow_id,
                "engine": occurrence.scope.account.binding.browser_engine.value,
                "profile_name": occurrence.scope.account.binding.browser_profile_name,
                "allowed_origins_json": json.dumps(
                    occurrence.scope.account.binding.allowed_origins
                ),
                "created_at": occurrence.claimed_at.isoformat(),
            }
        },
        "browser_actions": {},
        "external_effect_operations": {},
    }
    return (
        HistorySnapshot(MODERN_REVISION, tables),
        {
            ("recurring_search_grants", str(grant.id)): grant.model_dump(mode="json"),
            ("recurring_search_occurrences", occurrence.id): occurrence.model_dump(mode="json"),
        },
        {str(source.id): source.model_dump(mode="json")},
    )


def test_semantic_history_accepts_exact_read_only_receipts(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
) -> None:
    snapshot, payloads, sources = evidence(configured)
    validate_recurring_search_history(snapshot, payloads, sources, time.monotonic() + 10)


@pytest.mark.parametrize(
    "change",
    [
        "fingerprint",
        "account",
        "grant",
        "profile",
        "session",
        "missing_source",
        "browser_action",
        "effect",
        "deadline",
    ],
)
def test_semantic_history_rejects_changed_authority_or_effects(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant], change: str
) -> None:
    snapshot, payloads, sources = evidence(configured)
    payloads = deepcopy(payloads)
    grant = next(
        value for (table, _), value in payloads.items() if table == "recurring_search_grants"
    )
    occurrence = next(
        value for (table, _), value in payloads.items() if table == "recurring_search_occurrences"
    )
    if change == "fingerprint":
        grant["review_fingerprint"] = "a" * 64
    elif change == "account":
        grant["account_context_fingerprint"] = "a" * 64
    elif change == "grant":
        occurrence["grant_id"] = "00000000-0000-4000-8000-000000000001"
    elif change == "profile":
        occurrence["profile_id"] = "00000000-0000-4000-8000-000000000001"
    elif change == "session":
        snapshot.tables["browser_sessions"].clear()
    elif change == "missing_source":
        sources.clear()
    elif change == "browser_action":
        snapshot.tables["browser_actions"][("x",)] = {
            "session_id": next(iter(snapshot.tables["browser_sessions"]))[0]
        }
    elif change == "effect":
        snapshot.tables["external_effect_operations"][("x",)] = {
            "subject_type": "browser_session",
            "subject_id": next(iter(snapshot.tables["browser_sessions"]))[0],
        }
    with pytest.raises(RestoreHistoryError):
        validate_recurring_search_history(
            snapshot, payloads, sources, time.monotonic() + (-1 if change == "deadline" else 10)
        )
