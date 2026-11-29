"""Verify durable standing-search history without reviving execution authority."""

import time
from uuid import UUID

from job_apply_pro.domain.recurring_search import (
    RecurringSearchGrant,
    RecurringSearchOccurrence,
    recurring_search_review_fingerprint,
)
from job_apply_pro.domain.recurring_workflows import latest_due_occurrence
from job_apply_pro.domain.search_execution import SearchExecutionRecord
from job_apply_pro.services.search_execution import fingerprint
from job_apply_pro.services.search_execution_restore_history import _date, _require
from job_apply_pro.storage.restore_history_repository import (
    UNAVAILABLE,
    HistorySnapshot,
    RestoreHistoryError,
    checked_json,
)


def validate_recurring_search_history(
    snapshot: HistorySnapshot,
    payloads: dict[tuple[str, str], dict[str, object]],
    source_payloads: dict[str, dict[str, object]],
    deadline: float,
) -> None:
    """Old revisions and pauses are historical facts; none becomes current authority."""
    tables = snapshot.tables
    grants: dict[UUID, RecurringSearchGrant] = {}
    try:
        for row in tables["recurring_search_grants"].values():
            _require(time.monotonic() <= deadline)
            grant = RecurringSearchGrant.model_validate(
                payloads[("recurring_search_grants", str(row["id"]))]
            )
            _require(
                (str(grant.id), str(grant.profile_id), grant.revision, grant.state)
                == (row["id"], row["profile_id"], row["revision"], row["state"])
            )
            source = SearchExecutionRecord.model_validate(
                source_payloads[str(grant.source_execution_id)]
            )
            _require(
                source.scope == grant.scope
                and source.profile_id == grant.profile_id
                and source.state.value == "COMPLETED"
                and source.result is not None
            )
            assert source.result is not None
            _require(
                source.result.authority_context.account_context_fingerprint
                == grant.account_context_fingerprint
                and source.runtime_epoch == grant.runtime_epoch
                and source.result.captured_at <= grant.created_at
            )
            _require(recurring_search_review_fingerprint(grant) == grant.review_fingerprint)
            grants[grant.id] = grant
        seen_sessions: set[UUID] = set()
        for row in tables["recurring_search_occurrences"].values():
            _require(time.monotonic() <= deadline)
            occurrence = RecurringSearchOccurrence.model_validate(
                payloads[("recurring_search_occurrences", str(row["id"]))]
            )
            _require(
                (
                    occurrence.id,
                    str(occurrence.grant_id),
                    str(occurrence.profile_id),
                    occurrence.state,
                )
                == (row["id"], row["grant_id"], row["profile_id"], row["state"])
            )
            grant = grants[occurrence.grant_id]
            _require(
                occurrence.profile_id == grant.profile_id
                and occurrence.scope.policy == grant.scope.policy
                and occurrence.scope.account == grant.scope.account
                and occurrence.scope.execution_id != grant.scope.execution_id
                and occurrence.scope.browser_session_id != grant.scope.browser_session_id
                and occurrence.scope.browser_session_id not in seen_sessions
                and grant.created_at
                <= occurrence.occurrence.scheduled_at
                <= occurrence.claimed_at
                < grant.expires_at
                and latest_due_occurrence(grant.schedule, occurrence.claimed_at)
                == occurrence.occurrence
                and len(occurrence.listings) <= grant.max_results_per_run
            )
            seen_sessions.add(occurrence.scope.browser_session_id)
            for item in occurrence.listings:
                _require(
                    item.canonical_identity
                    == fingerprint(
                        {"profile_id": str(grant.profile_id), "url": item.evidence.canonical_url}
                    )
                )
            browser = tables["browser_sessions"].get((str(occurrence.scope.browser_session_id),))
            if browser is None:
                _require(occurrence.state != "COMPLETED")
            else:
                _require(
                    (browser["workflow_id"], browser["engine"], browser["profile_name"])
                    == (
                        occurrence.scope.workflow_id,
                        grant.scope.account.binding.browser_engine.value,
                        grant.scope.account.binding.browser_profile_name,
                    )
                )
                origins = checked_json(str(browser["allowed_origins_json"]))
                _require(
                    isinstance(origins, list)
                    and sorted(origins) == sorted(grant.scope.account.binding.allowed_origins)
                    and _date(browser["created_at"]) >= occurrence.claimed_at
                )
                _require(
                    not any(
                        action["session_id"] == browser["id"]
                        for action in tables["browser_actions"].values()
                    )
                )
                _require(
                    not any(
                        effect["subject_type"] == "browser_session"
                        and effect["subject_id"] == browser["id"]
                        for effect in tables["external_effect_operations"].values()
                    )
                )
    except RestoreHistoryError:
        raise
    except Exception as error:
        raise RestoreHistoryError(UNAVAILABLE) from error
