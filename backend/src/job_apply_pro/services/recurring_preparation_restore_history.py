"""Authenticate local preparation receipts against exact retained discovery evidence."""

import time

from job_apply_pro.domain.recurring_preparation import (
    RecurringPreparation,
    validate_preparation_source,
)
from job_apply_pro.domain.recurring_search import RecurringSearchGrant, RecurringSearchOccurrence
from job_apply_pro.services.search_execution_restore_history import _require
from job_apply_pro.storage.restore_history_repository import (
    UNAVAILABLE,
    HistorySnapshot,
    RestoreHistoryError,
)


def validate_recurring_preparation_history(
    snapshot: HistorySnapshot,
    payloads: dict[tuple[str, str], dict[str, object]],
    deadline: float,
) -> None:
    try:
        for row in snapshot.tables["recurring_search_preparations"].values():
            _require(time.monotonic() <= deadline)
            value = RecurringPreparation.model_validate(
                payloads[("recurring_search_preparations", str(row["id"]))]
            )
            _require(
                (
                    str(value.id),
                    str(value.profile_id),
                    value.occurrence_id,
                    value.listing.canonical_identity,
                )
                == (row["id"], row["profile_id"], row["occurrence_id"], row["canonical_identity"])
            )
            occurrence = RecurringSearchOccurrence.model_validate(
                payloads[("recurring_search_occurrences", value.occurrence_id)]
            )
            grant = RecurringSearchGrant.model_validate(
                payloads[("recurring_search_grants", str(value.grant_id))]
            )
            validate_preparation_source(value, occurrence, grant)
    except RestoreHistoryError:
        raise
    except Exception as error:
        raise RestoreHistoryError(UNAVAILABLE) from error
