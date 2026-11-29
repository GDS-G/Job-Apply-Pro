"""Scheduled grants retain authenticated historical scope and replay barriers on restore."""

import copy
import time
from typing import Any

import pytest
from sqlalchemy import text

from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.scheduled_application_restore_history import (
    validate_scheduled_application_history,
)
from job_apply_pro.storage.restore_history_repository import HistorySnapshot, RestoreHistoryError
from test_application_authorization import FixtureData
from test_application_authorization import fixture as fixture
from test_scheduled_applications import prepared


def snapshot(
    data: FixtureData,
) -> tuple[HistorySnapshot, dict[str, dict[str, Any]], dict[tuple[str, str], dict[str, Any]]]:
    names = [
        "scheduled_application_grants",
        "application_authorizations",
        "application_authorization_revisions",
        "application_authorization_steps",
        "candidate_profiles",
        "applications",
        "recurring_workflow_schedules",
        "recurring_workflow_budgets",
        "recurring_workflow_occurrences",
        "recurring_workflow_reservations",
    ]
    tables: dict[
        str, dict[tuple[str | int | float | None, ...], dict[str, str | int | float | None]]
    ] = {}
    payloads = {}
    application_payloads = {}
    contexts = {
        "application_authorizations": "application-authority",
        "application_authorization_revisions": "application-authority-revision",
        "application_authorization_steps": "application-authority-step",
    }
    with data[2]() as db:
        for name in names:
            rows = [dict(row) for row in db.execute(text(f"SELECT * FROM {name}")).mappings()]
            tables[name] = {
                (row["profile_id"] if name == "recurring_workflow_budgets" else row["id"],): row
                for row in rows
            }
            for row in rows:
                if name == "scheduled_application_grants":
                    payloads[row["id"]] = data[0]._cipher.decrypt_json(
                        row["encrypted_payload"], context=f"scheduled-application:{row['id']}:v1"
                    )
                elif name in contexts:
                    application_payloads[(name, row["id"])] = data[0]._cipher.decrypt_json(
                        row["encrypted_payload"], context=f"{contexts[name]}:{row['id']}:v1"
                    )
    return HistorySnapshot("20261107_0038", tables), payloads, application_payloads


@pytest.mark.parametrize(
    "state", ["PENDING", "ADMITTED", "REVOKED", "UNCERTAIN", "REVIEW_REQUIRED"]
)
def test_historical_scheduled_states_remain_valid(fixture: FixtureData, state: str) -> None:
    repo, grant, service, driver = prepared(fixture)
    if state == "ADMITTED":
        repo.admit(grant, utc_now())
    elif state == "REVOKED":
        admitted, _ = repo.admit(grant, utc_now())
        repo.revoke(
            grant.preview.profile_id,
            grant.preview.application_id,
            grant.id,
            admitted.revision,
            utc_now(),
        )
    elif state in {"UNCERTAIN", "REVIEW_REQUIRED"}:
        driver.fail = state == "UNCERTAIN"
        service.run_due(grant)
    # Later settings and original-authority revocation must not erase historical proof.
    repo.save_schedule(
        grant.preview.schedule.policy.model_copy(update={"enabled": False}), expected_revision=1
    )
    repo.set_profile_budget(grant.preview.profile_id, 0, expected_revision=1)
    repo.authorities.retire(grant.preview.authorization.id, 1, "REVOKED", utc_now())
    data = snapshot(fixture)
    validate_scheduled_application_history(*data, time.monotonic() + 10)


@pytest.mark.parametrize(
    "change", ["owner", "occurrence", "reservation", "canonical", "authority", "last_receipt"]
)
def test_scheduled_replay_or_context_forgery_is_rejected(fixture: FixtureData, change: str) -> None:
    _repo, grant, service, _ = prepared(fixture)
    service.run_due(grant)
    state, payloads, application_payloads = snapshot(fixture)
    state = copy.deepcopy(state)
    payload = payloads[str(grant.id)]
    row = state.tables["scheduled_application_grants"][(str(grant.id),)]
    if change == "owner":
        row["owner_token"] = "00000000-0000-4000-8000-000000000000"
    elif change == "occurrence":
        state.tables["recurring_workflow_occurrences"].clear()
    elif change == "reservation":
        state.tables["recurring_workflow_reservations"].clear()
    elif change == "canonical":
        payload["preview"]["canonical_identity"] = "0" * 64
    elif change == "authority":
        payload["preview"]["authorization"]["request"]["max_steps"] = 99
    else:
        payload["report"]["last_receipt_id"] = "other"
    with pytest.raises(RestoreHistoryError):
        validate_scheduled_application_history(
            state, payloads, application_payloads, time.monotonic() + 10
        )
