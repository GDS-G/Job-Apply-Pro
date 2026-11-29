"""Authenticate saved-search history without restoring permission or rewriting state."""

import hashlib
import json
import time
from datetime import UTC, datetime

from job_apply_pro.domain.search_execution import SearchExecutionRecord, SearchExecutionState
from job_apply_pro.domain.search_policy import ProviderAccountBinding, SearchPolicy
from job_apply_pro.storage.restore_history_repository import (
    UNAVAILABLE,
    HistorySnapshot,
    RestoreHistoryError,
    checked_json,
)


def _require(value: bool) -> None:
    if not value:
        raise RestoreHistoryError(UNAVAILABLE)


def _date(value: object) -> datetime:
    _require(isinstance(value, str))
    result = datetime.fromisoformat(str(value))
    return result.replace(tzinfo=UTC) if result.tzinfo is None else result


def validate_search_execution_history(
    snapshot: HistorySnapshot,
    payloads: dict[str, dict[str, object]],
    deadline: float,
) -> None:
    """Pinned old revisions and expired/uncertain records remain exact historical facts."""
    tables = snapshot.tables
    for row in tables["candidate_search_executions"].values():
        _require(time.monotonic() <= deadline)
        record = SearchExecutionRecord.model_validate(payloads[str(row["id"])])
        scope = record.scope
        _require(
            (
                str(record.id),
                str(record.profile_id),
                str(scope.policy.policy.id),
                scope.policy.revision,
                scope.workflow_id,
                str(scope.browser_session_id),
                record.state.value,
                record.revision,
                record.created_at,
                record.updated_at,
            )
            == (
                row["id"],
                row["profile_id"],
                row["policy_id"],
                row["policy_revision"],
                row["workflow_id"],
                row["browser_session_id"],
                row["state"],
                row["revision"],
                _date(row["created_at"]),
                _date(row["updated_at"]),
            )
        )
        expected_open = hashlib.sha256(
            json.dumps(
                {
                    "scope": scope.model_dump(mode="json"),
                    "profile": record.profile_fingerprint,
                    "expires_at": record.expires_at.isoformat(),
                    "operation": "OPEN_EXACT_SAVED_SEARCH",
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        _require(record.open_review_fingerprint == expected_open)
        policy_row = tables["candidate_search_policies"][(str(scope.policy.policy.id),)]
        account_row = tables["provider_account_bindings"][(str(scope.account.binding.id),)]
        _require(policy_row["profile_id"] == row["profile_id"] == account_row["profile_id"])
        _require(
            isinstance(policy_row["revision"], int) and isinstance(account_row["revision"], int)
        )
        assert isinstance(policy_row["revision"], int) and isinstance(account_row["revision"], int)
        _require(scope.policy.revision <= policy_row["revision"])
        _require(scope.account.revision <= account_row["revision"])
        if scope.policy.revision == policy_row["revision"]:
            _require(
                SearchPolicy.model_validate(checked_json(str(policy_row["policy_json"])))
                == scope.policy.policy
            )
        if scope.account.revision == account_row["revision"]:
            _require(
                ProviderAccountBinding.model_validate(
                    checked_json(str(account_row["binding_json"]))
                )
                == scope.account.binding
            )
        browser = tables["browser_sessions"].get((str(scope.browser_session_id),))
        if browser is None:
            _require(
                record.state
                in {
                    SearchExecutionState.PREPARED,
                    SearchExecutionState.OPENING,
                    SearchExecutionState.UNCERTAIN,
                    SearchExecutionState.HELD,
                }
            )
            _require(record.account_review is None and record.result is None)
        else:
            _require(
                (browser["workflow_id"], browser["engine"], browser["profile_name"])
                == (
                    scope.workflow_id,
                    scope.account.binding.browser_engine.value,
                    scope.account.binding.browser_profile_name,
                )
            )
            origins = checked_json(str(browser["allowed_origins_json"]))
            _require(isinstance(origins, list) and all(isinstance(v, str) for v in origins))
            assert isinstance(origins, list)
            _require(sorted(origins) == sorted(scope.account.binding.allowed_origins))
            _require(_date(browser["created_at"]) >= record.created_at)
            _require(
                not any(
                    a["session_id"] == browser["id"] for a in tables["browser_actions"].values()
                )
            )
            _require(
                not any(
                    e["subject_type"] == "browser_session" and e["subject_id"] == browser["id"]
                    for e in tables["external_effect_operations"].values()
                )
            )
        if record.account_review is not None:
            review = record.account_review
            _require(record.created_at <= review.observed_at <= record.updated_at)
            _require(review.expires_at > review.observed_at)
        if record.result is not None:
            _require(record.created_at <= record.result.captured_at <= record.updated_at)
        # Do not compare current runtime_epoch, expiry, candidate/account freshness,
        # or browser cookies here. Runtime enforces those after an exact restore.
