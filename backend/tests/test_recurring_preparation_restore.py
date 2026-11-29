"""Preparation evidence must survive restore without substitution or erasure."""

import time
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from job_apply_pro.config import get_settings
from job_apply_pro.services.recurring_preparation_restore_history import (
    validate_recurring_preparation_history,
)
from job_apply_pro.services.restore_history import ENCRYPTED
from job_apply_pro.storage.restore_history_policy import (
    COMPATIBLE_HISTORY_REVISIONS,
    EXACT_SETS,
    MODERN_REVISION,
    ROOTS,
)
from job_apply_pro.storage.restore_history_repository import HistorySnapshot, RestoreHistoryError
from test_recurring_preparation import prepared as prepared
from test_recurring_search import configured as configured
from test_search_policy import PROFILE
from test_search_policy import repository as repository


def evidence(prepared: Any) -> tuple[HistorySnapshot, dict[tuple[str, str], dict[str, object]]]:
    service, _, repo, request, occurrence = prepared
    value = repo.prepare(PROFILE, request).preparation
    grant = service.repository.get_grant(PROFILE, occurrence.grant_id)
    snapshot = HistorySnapshot(
        MODERN_REVISION,
        {
            "recurring_search_preparations": {
                (str(value.id),): {
                    "id": str(value.id),
                    "profile_id": str(PROFILE),
                    "occurrence_id": occurrence.id,
                    "canonical_identity": value.listing.canonical_identity,
                }
            }
        },
    )
    payloads = {
        ("recurring_search_preparations", str(value.id)): value.model_dump(mode="json"),
        ("recurring_search_occurrences", occurrence.id): occurrence.model_dump(mode="json"),
        ("recurring_search_grants", str(grant.id)): grant.model_dump(mode="json"),
    }
    return snapshot, payloads


def test_preparation_is_exact_encrypted_history(prepared: Any) -> None:
    assert "recurring_search_preparations" in ROOTS & EXACT_SETS
    assert COMPATIBLE_HISTORY_REVISIONS["20261107_0039"] == {"recurring_search_preparations"}
    assert ENCRYPTED["recurring_search_preparations"] == {
        "encrypted_payload": ("recurring-preparation:{id}:v1", True)
    }
    snapshot, payloads = evidence(prepared)
    validate_recurring_preparation_history(snapshot, payloads, time.monotonic() + 10)


@pytest.mark.parametrize(
    "change",
    [
        "missing_occurrence",
        "missing_grant",
        "fingerprint",
        "candidate",
        "ineligible",
        "index",
        "deadline",
    ],
)
def test_preparation_restore_rejects_substitution(prepared: Any, change: str) -> None:
    snapshot, payloads = evidence(prepared)
    payloads = deepcopy(payloads)
    key = next(key for key in payloads if key[0] == "recurring_search_preparations")
    if change.startswith("missing_"):
        table = (
            "recurring_search_occurrences"
            if change == "missing_occurrence"
            else "recurring_search_grants"
        )
        del payloads[next(key for key in payloads if key[0] == table)]
    elif change == "fingerprint":
        payloads[key]["source_fingerprint"] = "f" * 64
    elif change == "candidate":
        payloads[key]["profile_id"] = "00000000-0000-4000-8000-000000000099"
    elif change == "ineligible":
        listing = payloads[key]["listing"]
        assert isinstance(listing, dict)
        listing["disposition"] = "NO_MATCH"
    elif change == "index":
        next(iter(snapshot.tables["recurring_search_preparations"].values()))[
            "canonical_identity"
        ] = "f" * 64
    with pytest.raises(RestoreHistoryError):
        validate_recurring_preparation_history(
            snapshot, payloads, time.monotonic() + (-1 if change == "deadline" else 10)
        )


def test_preparation_migration_refuses_nonempty_downgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{(tmp_path / 'preparation.sqlite').as_posix()}"
    monkeypatch.setenv("JAP_DATABASE_URL", url)
    get_settings.cache_clear()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    engine = create_engine(url)
    try:
        command.upgrade(config, "20261107_0039")
        assert "recurring_search_preparations" not in inspect(engine).get_table_names()
        command.upgrade(config, MODERN_REVISION)
        command.downgrade(config, "20261107_0039")
        command.upgrade(config, MODERN_REVISION)
        with engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO recurring_search_preparations "
                    "(id,profile_id,occurrence_id,canonical_identity,encrypted_payload) "
                    "VALUES ('synthetic','synthetic','synthetic','synthetic','synthetic')"
                )
            )
        with pytest.raises(RuntimeError, match="must be preserved"):
            command.downgrade(config, "20261107_0039")
        assert "recurring_search_preparations" in inspect(engine).get_table_names()
    finally:
        engine.dispose()
        get_settings.cache_clear()
