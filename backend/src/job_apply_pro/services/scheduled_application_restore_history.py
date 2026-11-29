"""Validate historical scheduled authority without reactivation or live scope checks."""

import json
import time

from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorization,
    ApplicationStepReceipt,
)
from job_apply_pro.domain.recurring_workflows import PlannedOccurrence, latest_due_occurrence
from job_apply_pro.domain.scheduled_applications import (
    ScheduledApplicationGrant,
    next_application_occurrence,
)
from job_apply_pro.services.application_restore_history import _date, _require
from job_apply_pro.storage.restore_history_repository import (
    UNAVAILABLE,
    HistorySnapshot,
    RestoreHistoryError,
)


def validate_scheduled_application_history(
    snapshot: HistorySnapshot,
    payloads: dict[str, dict[str, object]],
    application_payloads: dict[tuple[str, str], dict[str, object]],
    deadline: float,
) -> None:
    tables = snapshot.tables
    try:
        revisions = {}
        for row in tables["application_authorization_revisions"].values():
            _require(time.monotonic() <= deadline)
            value = ApplicationAuthorization.model_validate(
                application_payloads[("application_authorization_revisions", str(row["id"]))]
            )
            revisions[(value.id, value.revision)] = value
        for row in tables["scheduled_application_grants"].values():
            _require(time.monotonic() <= deadline)
            grant = ScheduledApplicationGrant.model_validate(payloads[str(row["id"])])
            p, a = grant.preview, grant.preview.authorization
            _require(
                (
                    str(grant.id),
                    str(p.profile_id),
                    p.application_id,
                    a.id,
                    str(p.schedule.policy.id),
                    p.occurrence.id,
                    grant.revision,
                    grant.state,
                    p.runtime_epoch,
                    str(grant.admission_id) if grant.admission_id else None,
                    grant.issued_at,
                    grant.updated_at,
                )
                == (
                    row["id"],
                    row["profile_id"],
                    row["application_id"],
                    row["authorization_id"],
                    row["schedule_id"],
                    row["occurrence_id"],
                    row["revision"],
                    row["state"],
                    row["runtime_epoch"],
                    row["owner_token"],
                    _date(row["created_at"]),
                    _date(row["updated_at"]),
                )
            )
            _require(revisions[(a.id, a.revision)] == a)
            _require(a.updated_at <= grant.issued_at < a.request.expires_at)
            _require(
                next_application_occurrence(p.schedule.policy, grant.issued_at) == p.occurrence
            )
            _require(
                latest_due_occurrence(p.schedule.policy, p.occurrence.scheduled_at) == p.occurrence
            )
            profile = tables["candidate_profiles"][(str(p.profile_id),)]
            application = tables["applications"][(p.application_id,)]
            schedule = tables["recurring_workflow_schedules"][(str(p.schedule.policy.id),)]
            budget = tables["recurring_workflow_budgets"][(str(p.profile_id),)]
            _require(profile["id"] == str(p.profile_id))
            _require(
                (application["profile_id"], application["job_id"], application["workflow_id"])
                == (str(p.profile_id), a.context.job_id, a.context.workflow_id)
            )
            _require(
                schedule["profile_id"] == str(p.profile_id)
                and int(str(schedule["revision"])) >= p.schedule.revision
            )
            _require(int(str(budget["revision"])) >= p.budget.revision)
            if grant.admission_id is not None:
                occurrence = tables["recurring_workflow_occurrences"][(p.occurrence.id,)]
                stored = PlannedOccurrence.model_validate(
                    json.loads(str(occurrence["occurrence_json"]))
                )
                _require(
                    stored == p.occurrence
                    and occurrence["schedule_revision"] == p.schedule.revision
                )
                matches = [
                    r
                    for r in tables["recurring_workflow_reservations"].values()
                    if (r["profile_id"], r["canonical_identity"], r["occurrence_id"])
                    == (str(p.profile_id), p.canonical_identity, p.occurrence.id)
                ]
                _require(len(matches) == 1)
                reserved_at = _date(matches[0]["reserved_at"])
                _require(p.occurrence.scheduled_at <= reserved_at <= grant.updated_at)
                _require(grant.issued_at <= reserved_at < a.request.expires_at)
                if grant.report is not None and grant.report.last_receipt_id is not None:
                    receipt = ApplicationStepReceipt.model_validate(
                        application_payloads[
                            ("application_authorization_steps", grant.report.last_receipt_id)
                        ]
                    )
                    _require(receipt.authorization_id == a.id and receipt.issued_at >= reserved_at)
            else:
                _require(grant.report is None and grant.state in {"PENDING", "REVOKED", "BLOCKED"})
    except RestoreHistoryError:
        raise
    except Exception as error:
        raise RestoreHistoryError(UNAVAILABLE) from error
