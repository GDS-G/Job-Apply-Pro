"""Synthetic authenticated final receipt recovery; no real account or provider."""

import json
import time
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from job_apply_pro.browser.native_final_submission import (
    build_final_action,
    final_proof,
    submission_evidence,
)
from job_apply_pro.domain.final_submission import FinalSubmissionEvent, FinalSubmissionReceipt
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.final_submission_restore_history import (
    validate_final_submission_history,
)
from job_apply_pro.storage.models import BrowserActionRow
from job_apply_pro.storage.restore_history_policy import TABLES
from job_apply_pro.storage.restore_history_repository import HistorySnapshot, RestoreHistoryError
from test_final_submission import approve, confirmation, fixture


def seed(
    session: Session, tmp_path: Path, state: str = "CONFIRMED", *, reconciled: bool = False
) -> tuple[HistorySnapshot, dict[str, dict[str, Any]], FinalSubmissionReceipt]:
    service, f, request, _, before = fixture(session, tmp_path)
    preview = service.preview(f.application_id, request)
    now = utc_now()
    receipt = service.repository.admit(preview, approve(preview), now)
    if state != "DISPATCHING":
        if state == "UNCERTAIN":
            receipt = service.repository.append(
                receipt,
                FinalSubmissionEvent(
                    status="UNCERTAIN",
                    occurred_at=now + timedelta(milliseconds=40),
                    reason="UNPROVEN",
                ),
            )
        else:
            action_id = str(uuid4())
            action = build_final_action(preview, receipt.id)
            redacted = action.model_copy(
                update={"verification": action.verification.model_copy(update={"value": None})}
            )
            observed = confirmation(before).model_copy(
                update={"observed_at": now + timedelta(milliseconds=50 if reconciled else 20)}
            )
            session.add(
                BrowserActionRow(
                    id=action_id,
                    session_id=preview.context.browser_session_id,
                    sequence=1,
                    action_json=redacted.model_dump(mode="json"),
                    verified=not reconciled,
                    attempts=1,
                    observation_json=observed.model_dump(mode="json"),
                    error="UNPROVEN" if reconciled else None,
                    created_at=now + timedelta(milliseconds=30),
                )
            )
            session.commit()
            if reconciled:
                receipt = service.repository.append(
                    receipt,
                    FinalSubmissionEvent(
                        status="UNCERTAIN",
                        occurred_at=now + timedelta(milliseconds=40),
                        browser_action_id=action_id,
                        reason="UNPROVEN",
                    ),
                )
            receipt = service.repository.append(
                receipt,
                FinalSubmissionEvent(
                    status="CONFIRMED",
                    occurred_at=now + timedelta(milliseconds=60),
                    browser_action_id=action_id,
                    reason="RECONCILED_RECEIPT" if reconciled else "OBSERVED_RECEIPT",
                    evidence_observation=observed,
                    evidence_fingerprint=submission_evidence(
                        final_proof(preview, receipt.id), observed
                    ),
                ),
            )
    tables = {}
    for name, definition in TABLES.items():
        rows = session.execute(text(f'SELECT * FROM "{name}"')).mappings()
        tables[name] = {tuple(row[k] for k in definition.key): dict(row) for row in rows}
    snapshot = HistorySnapshot(revision="20261107_0038", tables=tables)
    payloads = {receipt.id: receipt.model_dump(mode="json")}
    return snapshot, payloads, receipt


def validate(snapshot: HistorySnapshot, payloads: dict[str, dict[str, Any]]) -> None:
    validate_final_submission_history(snapshot, payloads, {}, time.monotonic() + 10)


@pytest.mark.parametrize("state", ["DISPATCHING", "UNCERTAIN", "CONFIRMED"])
def test_final_history_preserves_state_and_valid_observation_before_action_row(
    session: Session, tmp_path: Path, state: str
) -> None:
    snapshot, payloads, _ = seed(session, tmp_path, state)
    before = deepcopy(snapshot.tables)
    validate(snapshot, payloads)
    assert snapshot.tables == before


def test_read_only_reconciled_receipt_requires_later_evidence(
    session: Session, tmp_path: Path
) -> None:
    snapshot, payloads, receipt = seed(session, tmp_path, reconciled=True)
    validate(snapshot, payloads)
    payloads[receipt.id]["events"][-1]["evidence_observation"]["observed_at"] = (
        receipt.events[0].occurred_at + timedelta(milliseconds=10)
    ).isoformat()
    with pytest.raises(RestoreHistoryError):
        validate(snapshot, payloads)


@pytest.mark.parametrize(
    "change",
    [
        "header",
        "missing_action",
        "action",
        "session",
        "unverified",
        "attempts",
        "error",
        "observation",
        "fingerprint",
        "future_evidence",
    ],
)
def test_tampered_final_history_cannot_recreate_confirmed_evidence(
    session: Session, tmp_path: Path, change: str
) -> None:
    snapshot, payloads, receipt = seed(session, tmp_path)
    row = snapshot.tables["final_submission_receipts"][(receipt.id,)]
    event = payloads[receipt.id]["events"][-1]
    action = snapshot.tables["browser_actions"][(event["browser_action_id"],)]
    if change == "header":
        row["revision"] = 99
    elif change == "missing_action":
        snapshot.tables["browser_actions"].clear()
    elif change == "action":
        action["action_json"] = json.dumps({"kind": "SCREENSHOT"})
    elif change == "session":
        action["session_id"] = "foreign"
    elif change == "unverified":
        action["verified"] = 0
    elif change == "attempts":
        action["attempts"] = 2
    elif change == "error":
        action["error"] = "UNPROVEN"
    elif change == "observation":
        action["observation_json"] = json.dumps({"url": "https://wrong.example"})
    elif change == "fingerprint":
        event["evidence_fingerprint"] = "f" * 64
    elif change == "future_evidence":
        event["evidence_observation"]["observed_at"] = (
            receipt.events[-1].occurred_at + timedelta(seconds=1)
        ).isoformat()
    with pytest.raises(RestoreHistoryError):
        validate(snapshot, payloads)
