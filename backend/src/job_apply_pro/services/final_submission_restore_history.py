"""Authenticate immutable final admission and exact confirmation evidence offline."""

import time

from job_apply_pro.browser.native_final_submission import (
    build_final_action,
    final_proof,
    submission_evidence,
)
from job_apply_pro.domain.browser import BrowserAction, BrowserObservation
from job_apply_pro.domain.employer_handoff import EmployerDestinationBinding
from job_apply_pro.domain.final_submission import FinalSubmissionReceipt
from job_apply_pro.services.application_restore_history import _context, _date, _require
from job_apply_pro.storage.restore_history_repository import (
    UNAVAILABLE,
    HistorySnapshot,
    RestoreHistoryError,
    checked_json,
)


def validate_final_submission_history(
    snapshot: HistorySnapshot,
    payloads: dict[str, dict[str, object]],
    employer_payloads: dict[tuple[str, str], dict[str, object]],
    deadline: float,
) -> None:
    bindings = {}
    try:
        for row in snapshot.tables["employer_destination_binding_revisions"].values():
            value = EmployerDestinationBinding.model_validate(
                employer_payloads[("employer_destination_binding_revisions", str(row["id"]))]
            )
            bindings[(value.id, value.revision)] = value
        for row in snapshot.tables["final_submission_receipts"].values():
            _require(time.monotonic() <= deadline)
            receipt = FinalSubmissionReceipt.model_validate(payloads[str(row["id"])])
            c = receipt.preview.context
            _require(
                (
                    receipt.id,
                    c.application_id,
                    c.profile_id,
                    c.job_id,
                    c.run_id,
                    c.browser_session_id,
                    len(receipt.events),
                    receipt.status,
                    receipt.preview.review_fingerprint,
                    receipt.events[0].occurred_at,
                    receipt.events[-1].occurred_at,
                )
                == (
                    row["id"],
                    row["application_id"],
                    row["profile_id"],
                    row["job_id"],
                    row["run_id"],
                    row["browser_session_id"],
                    row["revision"],
                    row["status"],
                    row["review_fingerprint"],
                    _date(row["created_at"]),
                    _date(row["updated_at"]),
                )
            )
            _context(snapshot, c, bindings)
            expected = build_final_action(receipt.preview, receipt.id)
            redacted = expected.model_copy(
                update={"verification": expected.verification.model_copy(update={"value": None})}
            )
            for event in receipt.events:
                if event.browser_action_id is None:
                    continue
                action = snapshot.tables["browser_actions"][(event.browser_action_id,)]
                _require(action["session_id"] == c.browser_session_id)
                _require(
                    receipt.events[0].occurred_at
                    <= _date(action["created_at"])
                    <= event.occurred_at
                )
                _require(action["attempts"] == 1)
                _require(
                    BrowserAction.model_validate(checked_json(str(action["action_json"])))
                    == redacted
                )
                if event.status == "CONFIRMED":
                    _require(event.evidence_observation is not None)
                    assert event.evidence_observation is not None
                    observed = event.evidence_observation
                    _require(
                        receipt.events[0].occurred_at <= observed.observed_at <= event.occurred_at
                    )
                    if event.reason == "OBSERVED_RECEIPT":
                        _require(action["verified"] == 1 and action["error"] is None)
                        _require(
                            BrowserObservation.model_validate(
                                checked_json(str(action["observation_json"]))
                            )
                            == observed
                        )
                    else:
                        _require(observed.observed_at >= _date(action["created_at"]))
                    _require(
                        submission_evidence(
                            final_proof(receipt.preview, receipt.id), event.evidence_observation
                        )
                        == event.evidence_fingerprint
                    )
    except (KeyError, TypeError, ValueError, OverflowError):
        raise RestoreHistoryError(UNAVAILABLE) from None
