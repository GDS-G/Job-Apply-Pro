"""Bounded historical closure for derived application grants; never activates authority."""

import json
import time
from collections import Counter
from datetime import UTC, datetime

from job_apply_pro.browser.native_application_operations import (
    NativeNavigationProof,
    verify_navigation,
)
from job_apply_pro.browser.operation_permits import action_fingerprint
from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorization,
    ApplicationStepReceipt,
    AuthorizedApplicationAction,
    authority_fingerprint,
)
from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserActionKind,
    BrowserObservation,
    VerificationKind,
)
from job_apply_pro.domain.employer_handoff import EmployerDestinationBinding
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.services.application_coordinator import ApplicationEffectEvidence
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


def validate_continuation_history(
    snapshot: HistorySnapshot,
    revisions: dict[str, dict[int, ApplicationAuthorization]],
    steps: dict[str, dict[int, ApplicationStepReceipt]],
    bindings: dict[tuple[str, int], EmployerDestinationBinding],
    cipher: SensitiveDataCipher,
    deadline: float,
) -> None:
    tables = snapshot.tables
    counts = Counter(
        str(row["operation_id"]) for row in tables["external_effect_attempts"].values()
    )
    used_actions: set[str] = set()
    for grant_id, history in revisions.items():
        receipts = {value.id: value for value in steps.get(grant_id, {}).values()}
        for revision, grant in history.items():
            _require(time.monotonic() <= deadline)
            if revision == 1 or grant.status != "ACTIVE":
                continue
            link = grant.continuations[-1]
            prior = history[revision - 1]
            before, after = prior.effective_context, grant.effective_context
            receipt = receipts[link.receipt_id]
            _require(receipt.authorization_revision == prior.revision)
            _require(receipt.context_fingerprint == before.fingerprint)
            _require(receipt.state == "VERIFIED")
            _require(receipt.plan.action is AuthorizedApplicationAction.NAVIGATE)
            _require(receipt.plan.page_fingerprint == link.from_page_fingerprint)
            _require(
                prior.updated_at <= receipt.issued_at <= receipt.updated_at <= grant.updated_at
            )
            _require(grant.updated_at < grant.request.expires_at)
            _require(link.browser_action_id not in used_actions)
            used_actions.add(link.browser_action_id)
            row = tables["browser_actions"][(link.browser_action_id,)]
            action = BrowserAction.model_validate(checked_json(str(row["action_json"])))
            observed = BrowserObservation.model_validate(checked_json(str(row["observation_json"])))
            _require(row["session_id"] == before.browser_session_id)
            _require(row["verified"] == 1 and row["attempts"] == 1 and row["error"] is None)
            _require(action.kind is BrowserActionKind.CLICK)
            _require(action.verification.kind is VerificationKind.APPLICATION_STAGE_ADVANCED)
            _require(action.verification.value is not None)
            _require(action_fingerprint(action) == link.action_fingerprint)
            proof = NativeNavigationProof.model_validate(
                checked_json(action.verification.value or "")
            )
            _require(proof.source_page_fingerprint == link.from_page_fingerprint)
            _require(proof.origin == before.origin and verify_navigation(proof, observed))
            authority = observed.authority_context
            _require(authority is not None)
            assert authority is not None
            _require(
                (
                    observed.origin,
                    observed.page_fingerprint,
                    authority.browser_context_id,
                    authority.account_context_fingerprint,
                    authority.current_url_fingerprint,
                )
                == (
                    before.origin,
                    link.to_page_fingerprint,
                    before.browser_context_id,
                    before.account_context_fingerprint,
                    after.current_url_fingerprint,
                )
            )
            effect = ApplicationEffectEvidence(
                receipt_id=receipt.id,
                application_id=before.application_id,
                run_id=before.run_id,
                browser_session_id=before.browser_session_id,
                operation_key=receipt.plan.operation_key,
                page_fingerprint_before=link.from_page_fingerprint,
                page_fingerprint_after=link.to_page_fingerprint,
                execution_id=link.browser_action_id,
                action_fingerprint=link.action_fingerprint,
                verified=True,
            )
            _require(
                receipt.result_fingerprint == authority_fingerprint(effect.model_dump(mode="json"))
            )
            attempt = tables["external_effect_attempts"][(link.browser_action_id,)]
            operation = tables["external_effect_operations"][(attempt["operation_id"],)]
            _require(counts[str(operation["id"])] == 1 and attempt["sequence"] == 1)
            native_key = f"authorized-browser:{receipt.id}".encode()
            _require(
                operation["claim_fingerprint"]
                == cipher.keyed_fingerprint(native_key, context="external-effect-claim-v1")
            )
            _require(
                attempt["native_key_fingerprint"]
                == cipher.keyed_fingerprint(native_key, context="external-effect-native-key-v1")
            )
            _require(operation["kind"] == "BROWSER_ACTION")
            _require(operation["subject_type"] == "browser_session")
            _require(operation["subject_id"] == before.browser_session_id)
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
            for value in (attempt, operation):
                _require(value["status"] == "CONFIRMED" and value["error_code"] is None)
                _require(value["result_reference"] == f"browser-action:{link.browser_action_id}")
                _require(value["result_fingerprint"] == result_fingerprint)
                _require(
                    _date(row["created_at"]) <= _date(value["completed_at"]) <= receipt.updated_at
                )
            _require(
                receipt.issued_at <= _date(operation["created_at"]) <= _date(attempt["created_at"])
            )
            _require(_date(attempt["created_at"]) <= _date(row["created_at"]) <= receipt.updated_at)
            _require(observed.observed_at.tzinfo is not None)
            _require(receipt.issued_at <= observed.observed_at <= _date(row["created_at"]))
            if before.destination_binding_id is not None:
                binding = bindings[
                    (before.destination_binding_id, after.destination_binding_revision or 0)
                ]
                employer_link = binding.continuation
                _require(binding.status == "ACTIVE" and employer_link is not None)
                assert employer_link is not None
                _require(
                    (
                        employer_link.prior_revision,
                        employer_link.browser_action_id,
                        employer_link.action_fingerprint,
                        employer_link.from_url_fingerprint,
                        employer_link.from_page_fingerprint,
                    )
                    == (
                        before.destination_binding_revision,
                        link.browser_action_id,
                        link.action_fingerprint,
                        before.current_url_fingerprint,
                        link.from_page_fingerprint,
                    )
                )
                _require(binding.destination_url_fingerprint == after.current_url_fingerprint)
                _require(binding.page_fingerprint == link.to_page_fingerprint)
                _require(receipt.updated_at <= binding.updated_at <= grant.updated_at)
            else:
                _require(observed.private_context is None)
            for next_receipt in receipts.values():
                if next_receipt.sequence > receipt.sequence:
                    _require(next_receipt.authorization_revision >= revision)
                    _require(grant.updated_at <= next_receipt.issued_at)
