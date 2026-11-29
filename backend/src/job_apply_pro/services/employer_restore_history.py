"""Authenticate employer authority history without reviving or refreshing it."""

import json
import time
from datetime import UTC, datetime

from job_apply_pro.browser.native_application_operations import (
    NativeNavigationProof,
    verify_navigation,
)
from job_apply_pro.browser.operation_permits import action_fingerprint
from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserActionKind,
    BrowserObservation,
    VerificationKind,
)
from job_apply_pro.domain.employer_handoff import (
    EmployerDestinationBinding,
    EmployerHandoffAdmission,
    EmployerSourceContext,
)
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.storage.restore_history_repository import (
    UNAVAILABLE,
    HistorySnapshot,
    RestoreHistoryError,
    Row,
    checked_json,
)


def _require(condition: bool) -> None:
    if not condition:
        raise RestoreHistoryError(UNAVAILABLE)


def _date(value: object) -> datetime:
    _require(isinstance(value, str))
    parsed = datetime.fromisoformat(str(value))
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def _dates(row: Row, value: EmployerHandoffAdmission | EmployerDestinationBinding) -> None:
    _require(value.created_at.tzinfo is not None and value.updated_at.tzinfo is not None)
    _require(_date(row["created_at"]) == value.created_at)
    _require(_date(row["updated_at"]) == value.updated_at)
    _require(value.updated_at >= value.created_at)


def _context(snapshot: HistorySnapshot, context: EmployerSourceContext, source_page: str) -> None:
    tables = snapshot.tables
    app = tables["applications"][(context.application_id,)]
    _require(
        (app["job_id"], app["profile_id"], app["workflow_id"])
        == (context.job_id, context.profile_id, context.workflow_id)
    )
    source = tables["supervised_portal_runs"][(context.source_run_id,)]
    session = tables["browser_sessions"][(context.source_session_id,)]
    source_workflow = context.source_workflow_id
    _require(source["browser_session_id"] == context.source_session_id)
    _require(source["workflow_id"] == session["workflow_id"] == source_workflow)
    if source_workflow != context.workflow_id:
        saved = tables["job_discovery_snapshots"][(context.job_id,)]
        data = checked_json(str(saved["review_json"]))
        _require(isinstance(data, dict))
        assert isinstance(data, dict)
        capture = data.get("capture")
        _require(isinstance(capture, dict))
        assert isinstance(capture, dict)
        _require(
            (
                capture.get("workflow_id"),
                capture.get("run_id"),
                capture.get("browser_session_id"),
                capture.get("page_fingerprint"),
            )
            == (source_workflow, context.source_run_id, context.source_session_id, source_page)
        )
    version = tables["document_versions"][(context.document_version_id,)]
    document = tables["documents"][(version["document_id"],)]
    _require(version["sha256"] == context.document_sha256)
    _require(document["profile_id"] == context.profile_id)


def _continuation(
    snapshot: HistorySnapshot,
    value: EmployerDestinationBinding,
    history: dict[int, EmployerDestinationBinding],
    used_actions: set[str],
    attempt_counts: dict[str, int],
    cipher: SensitiveDataCipher,
) -> None:
    proof_record = value.continuation
    if proof_record is None:
        return
    # Look up bounded, already collected revisions, never allocate from a stored integer.
    prior = history[proof_record.prior_revision]
    first = history[proof_record.prior_revision + 1]
    _require(prior.status == first.status == "ACTIVE")
    _require(first.continuation == proof_record)
    if value.revision != first.revision:
        previous = history[value.revision - 1]
        _require(value.status == "REVOKED" and previous.status == "ACTIVE")
        _require(previous.continuation == proof_record)
        _require(
            value.model_dump(exclude={"revision", "status", "updated_at"})
            == previous.model_dump(exclude={"revision", "status", "updated_at"})
        )
        return
    _require(proof_record.browser_action_id not in used_actions)
    used_actions.add(proof_record.browser_action_id)
    _require(proof_record.from_url_fingerprint == prior.destination_url_fingerprint)
    _require(
        value.model_dump(
            exclude={
                "revision",
                "updated_at",
                "destination_url_fingerprint",
                "page_fingerprint",
                "observation_sequence",
                "continuation",
            }
        )
        == prior.model_dump(
            exclude={
                "revision",
                "updated_at",
                "destination_url_fingerprint",
                "page_fingerprint",
                "observation_sequence",
                "continuation",
            }
        )
    )
    row = snapshot.tables["browser_actions"][(proof_record.browser_action_id,)]
    action = BrowserAction.model_validate(checked_json(str(row["action_json"])))
    observed = BrowserObservation.model_validate(checked_json(str(row["observation_json"])))
    _require(row["session_id"] == value.browser_session_id)
    _require(row["verified"] == 1 and row["error"] is None and row["attempts"] == 1)
    attempt = snapshot.tables["external_effect_attempts"][(proof_record.browser_action_id,)]
    operation = snapshot.tables["external_effect_operations"][(attempt["operation_id"],)]
    _require(attempt_counts[str(operation["id"])] == 1 and attempt["sequence"] == 1)
    _require(operation["kind"] == "BROWSER_ACTION")
    _require(operation["subject_type"] == "browser_session")
    _require(operation["subject_id"] == value.browser_session_id)
    _require(operation["actor"] == "browser-runtime")
    _require(operation["policy_version"] == "external-effects-v1")
    _require(attempt["provider"] == "playwright" and attempt["target_code"] == "CLICK")
    _require(attempt["request_fingerprint"] == operation["request_fingerprint"])
    result_fingerprint = cipher.keyed_fingerprint(
        json.dumps(
            {"verified": True, "page_fingerprint": observed.page_fingerprint},
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8"),
        context="external-effect-request-v1",
    )
    for effect in (attempt, operation):
        _require(effect["status"] == "CONFIRMED" and effect["error_code"] is None)
        _require(effect["result_reference"] == f"browser-action:{proof_record.browser_action_id}")
        _require(effect["result_fingerprint"] == result_fingerprint)
        _require(_date(row["created_at"]) <= _date(effect["completed_at"]) <= value.updated_at)
    _require(prior.updated_at <= _date(operation["created_at"]) <= _date(attempt["created_at"]))
    _require(_date(attempt["created_at"]) <= _date(row["created_at"]))
    _require(action.kind is BrowserActionKind.CLICK)
    _require(action_fingerprint(action) == proof_record.action_fingerprint)
    _require(action.verification.kind is VerificationKind.APPLICATION_STAGE_ADVANCED)
    _require(action.verification.value is not None)
    assert action.verification.value is not None
    proof = NativeNavigationProof.model_validate(checked_json(action.verification.value))
    _require(proof.source_page_fingerprint == proof_record.from_page_fingerprint)
    _require(proof.origin == prior.destination_origin)
    _require(verify_navigation(proof, observed))
    private = observed.private_context
    _require(private is not None)
    assert private is not None
    _require(
        (
            private.current_url_fingerprint,
            private.browser_context_id,
            private.account_context_fingerprint,
            private.target_fingerprint,
            observed.origin,
            observed.page_fingerprint,
        )
        == (
            value.destination_url_fingerprint,
            prior.browser_context_id,
            prior.account_context_fingerprint,
            prior.destination_target_fingerprint,
            value.destination_origin,
            value.page_fingerprint,
        )
    )
    _require(value.observation_sequence >= observed.sequence > prior.observation_sequence)
    _require(observed.observed_at.tzinfo is not None)
    _require(
        prior.updated_at <= observed.observed_at <= _date(row["created_at"]) <= value.updated_at
    )
    if observed.structured_job_postings:
        _require(observed.structured_job_postings_complete)
        _require(
            sum(
                (posting.employer, posting.title, posting.identifier)
                == (prior.identity.employer, prior.identity.title, prior.identity.job_identifier)
                for posting in observed.structured_job_postings
            )
            == 1
        )


def validate_employer_history(
    snapshot: HistorySnapshot,
    payloads: dict[tuple[str, str], dict[str, object]],
    deadline: float,
    cipher: SensitiveDataCipher,
) -> None:
    """Check authenticated headers, exact relationships and complete revision history.

    Expiry, current account state and readiness are deliberately not refreshed.
    Restored authority must still pass the live runtime gates before every effect.
    """
    tables = snapshot.tables
    admissions: dict[str, EmployerHandoffAdmission] = {}
    bindings: dict[str, EmployerDestinationBinding] = {}
    revisions: dict[str, dict[int, EmployerDestinationBinding]] = {}
    used_actions: set[str] = set()
    attempt_counts: dict[str, int] = {}
    for attempt_row in tables["external_effect_attempts"].values():
        operation_id = str(attempt_row["operation_id"])
        attempt_counts[operation_id] = attempt_counts.get(operation_id, 0) + 1
    try:
        for row in tables["employer_handoff_admissions"].values():
            _require(time.monotonic() <= deadline)
            admission_value = EmployerHandoffAdmission.model_validate(
                payloads[("employer_handoff_admissions", str(row["id"]))]
            )
            _require(
                (
                    admission_value.id,
                    admission_value.context.application_id,
                    admission_value.context.source_run_id,
                    admission_value.context.source_session_id,
                    admission_value.target_session_id,
                    admission_value.state,
                    admission_value.review_fingerprint,
                )
                == (
                    row["id"],
                    row["application_id"],
                    row["source_run_id"],
                    row["source_session_id"],
                    row["target_session_id"],
                    row["state"],
                    row["review_fingerprint"],
                )
            )
            _dates(row, admission_value)
            _require(admission_value.expires_at.tzinfo is not None)
            _require(
                _date(row["expires_at"]) == admission_value.expires_at > admission_value.created_at
            )
            _context(snapshot, admission_value.context, admission_value.source_page_fingerprint)
            if admission_value.state == "PREPARED":
                _require(admission_value.target_session_id is None)
            if admission_value.state in {"LAUNCHING", "LAUNCHED", "UNCERTAIN"}:
                _require(admission_value.target_session_id is not None)
            if admission_value.target_session_id is not None:
                sidecar = tables["employer_target_sessions"][(admission_value.target_session_id,)]
                _require(sidecar["admission_id"] == admission_value.id)
            admissions[admission_value.id] = admission_value
        for row in tables["employer_target_sessions"].values():
            _require(time.monotonic() <= deadline)
            admission = admissions[str(row["admission_id"])]
            session = tables["browser_sessions"][(row["session_id"],)]
            _require(row["private_navigation"] == row["requires_destination_binding"] == 1)
            _require(row["recovery_policy"] == "fresh_admission_required")
            _require(admission.target_session_id == row["session_id"])
            _require(session["workflow_id"] == admission.context.workflow_id)
            _require(session["profile_name"] == admission.target_profile_name)
            _require(
                checked_json(str(session["allowed_origins_json"])) == [admission.target.origin]
            )
            _require(_date(row["created_at"]) == _date(session["created_at"]))
        for row in tables["employer_destination_bindings"].values():
            value = EmployerDestinationBinding.model_validate(
                payloads[("employer_destination_bindings", str(row["id"]))]
            )
            _require(
                (
                    value.id,
                    value.context.application_id,
                    value.run_id,
                    value.browser_session_id,
                    value.revision,
                    value.status,
                    value.review_fingerprint,
                )
                == (
                    row["id"],
                    row["application_id"],
                    row["run_id"],
                    row["browser_session_id"],
                    row["revision"],
                    row["status"],
                    row["review_fingerprint"],
                )
            )
            _dates(row, value)
            bindings[value.id] = value
        for row in tables["employer_destination_binding_revisions"].values():
            value = EmployerDestinationBinding.model_validate(
                payloads[("employer_destination_binding_revisions", str(row["id"]))]
            )
            _require(
                (value.id, value.revision, value.status)
                == (row["binding_id"], row["revision"], row["status"])
            )
            _require(_date(row["created_at"]) == value.updated_at)
            history = revisions.setdefault(value.id, {})
            _require(value.revision not in history)
            history[value.revision] = value
        for binding_id, head in bindings.items():
            _require(time.monotonic() <= deadline)
            history = revisions[binding_id]
            _require(head.revision == len(history))
            _require(set(history) == set(range(1, len(history) + 1)))
            _require(history[head.revision] == head)
            _require(history[1].status == "PREPARED")
            previous_time = head.created_at
            for index in sorted(history):
                _require(time.monotonic() <= deadline)
                value = history[index]
                _continuation(snapshot, value, history, used_actions, attempt_counts, cipher)
                admission = admissions[value.admission_id]
                _require(
                    (
                        value.context.application_id,
                        value.run_id,
                        value.browser_session_id,
                        value.admission_id,
                        value.created_at,
                    )
                    == (
                        head.context.application_id,
                        head.run_id,
                        head.browser_session_id,
                        head.admission_id,
                        head.created_at,
                    )
                )
                _require(value.updated_at >= previous_time)
                # Iterate chronology separately below; SQL row order is not trusted.
                _context(snapshot, value.context, admission.source_page_fingerprint)
                _require(value.context == admission.context)
                _require(admission.state == "LAUNCHED")
                _require(admission.target_session_id == value.browser_session_id)
                _require(value.destination_origin == admission.target.origin)
                _require(value.destination_target_fingerprint == admission.target.fingerprint)
                run = tables["supervised_portal_runs"][(value.run_id,)]
                _require(
                    (run["workflow_id"], run["browser_session_id"])
                    == (value.context.workflow_id, value.browser_session_id)
                )
            ordered = [history[index].updated_at for index in sorted(history)]
            _require(ordered == sorted(ordered))
        _require(set(revisions) == set(bindings))
    except (KeyError, TypeError, ValueError):
        raise RestoreHistoryError(UNAVAILABLE) from None
