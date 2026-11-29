"""Authenticate application history without reviving grants or clearing effect barriers."""

import time
from datetime import UTC, datetime
from itertools import pairwise

from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorityContext,
    ApplicationAuthorization,
    ApplicationStepReceipt,
    AuthorizedApplicationAction,
)
from job_apply_pro.domain.employer_handoff import EmployerDestinationBinding
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.services.application_continuation_history import validate_continuation_history
from job_apply_pro.storage.restore_history_repository import (
    UNAVAILABLE,
    HistorySnapshot,
    RestoreHistoryError,
)


def _require(condition: bool) -> None:
    if not condition:
        raise RestoreHistoryError(UNAVAILABLE)


def _date(value: object) -> datetime:
    _require(isinstance(value, str))
    parsed = datetime.fromisoformat(str(value))
    # SQLite's reviewed ORM representation omits the UTC offset in SQL headers.
    # Authenticated domain timestamps, by contrast, must always carry an offset.
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def _context(
    snapshot: HistorySnapshot,
    context: ApplicationAuthorityContext,
    bindings: dict[tuple[str, int], EmployerDestinationBinding],
) -> None:
    tables = snapshot.tables
    application = tables["applications"][(context.application_id,)]
    _require(
        (application["profile_id"], application["job_id"], application["workflow_id"])
        == (context.profile_id, context.job_id, context.workflow_id)
    )
    _require((context.profile_id,) in tables["candidate_profiles"])
    _require((context.job_id,) in tables["job_discovery_snapshots"])
    run = tables["supervised_portal_runs"][(context.run_id,)]
    browser = tables["browser_sessions"][(context.browser_session_id,)]
    _require(
        (run["workflow_id"], run["browser_session_id"], run["portal"])
        == (context.workflow_id, context.browser_session_id, context.portal)
    )
    _require(
        (browser["workflow_id"], browser["profile_name"], browser["engine"])
        == (context.workflow_id, context.profile_name, context.engine)
    )
    if context.document_version_id is not None:
        version = tables["document_versions"][(context.document_version_id,)]
        document = tables["documents"][(version["document_id"],)]
        _require(version["sha256"] == context.document_sha256)
        _require(document["profile_id"] == context.profile_id)
    for pin in context.answers:
        answer = tables["application_answers"][(pin.answer_id,)]
        _require(
            (answer["application_id"], answer["profile_id"], answer["job_id"])
            == (context.application_id, context.profile_id, context.job_id)
        )
        revision = answer["revision"]
        _require(isinstance(revision, int) and revision >= pin.revision)
    if context.destination_binding_id is not None:
        assert context.destination_binding_revision is not None
        binding = bindings[(context.destination_binding_id, context.destination_binding_revision)]
        _require(binding.status == "ACTIVE")
        _require(
            (
                binding.context.application_id,
                binding.context.profile_id,
                binding.context.job_id,
                binding.context.workflow_id,
                binding.run_id,
                binding.browser_session_id,
                binding.destination_origin,
                binding.context.document_version_id,
                binding.context.document_sha256,
            )
            == (
                context.application_id,
                context.profile_id,
                context.job_id,
                context.workflow_id,
                context.run_id,
                context.browser_session_id,
                context.origin,
                context.document_version_id,
                context.document_sha256,
            )
        )
    else:
        _require((context.browser_session_id,) not in tables["employer_target_sessions"])
    # Do not compare current eligibility, answers, readiness, selected resume,
    # account, URL or source fingerprints. They may legitimately have changed
    # since this immutable grant was issued, including after its revocation.


def _chain(head: ApplicationAuthorization, history: dict[int, ApplicationAuthorization]) -> None:
    # Cardinality is bounded before any sequence allocation from database integers.
    _require(1 <= head.revision <= 22 and len(history) == head.revision)
    _require(set(history) == set(range(1, len(history) + 1)))
    _require(history[head.revision] == head)
    first = history[1]
    _require(first.status == "ACTIVE" and first.updated_at == first.issued_at)
    _require(not first.continuations)
    previous = first
    for revision in sorted(history):
        value = history[revision]
        _require(
            (value.context, value.request, value.issued_at)
            == (first.context, first.request, first.issued_at)
        )
        _require(value.updated_at >= previous.updated_at)
        if revision > 1:
            _require(previous.status == "ACTIVE")
            if value.status == "ACTIVE":
                _require(value.continuations[:-1] == previous.continuations)
                _require(value.continuations[-1].prior_revision == previous.revision)
            else:
                _require(revision == head.revision)
                _require(value.continuations == previous.continuations)
        previous = value


def _plan(receipt: ApplicationStepReceipt, grant: ApplicationAuthorization) -> None:
    plan, context = receipt.plan, grant.context
    if plan.action is AuthorizedApplicationAction.FIELD:
        _require(
            any(
                (pin.answer_id, pin.revision, pin.content_fingerprint)
                == (plan.answer_id, plan.answer_revision, plan.answer_fingerprint)
                for pin in context.answers
            )
        )
    elif plan.action is AuthorizedApplicationAction.DOCUMENT_UPLOAD:
        _require(
            (plan.document_version_id, plan.document_sha256)
            == (context.document_version_id, context.document_sha256)
        )


def validate_application_history(
    snapshot: HistorySnapshot,
    payloads: dict[tuple[str, str], dict[str, object]],
    employer_payloads: dict[tuple[str, str], dict[str, object]],
    deadline: float,
    cipher: SensitiveDataCipher,
) -> None:
    """Check authenticated snapshots, immutable scope and durable replay barriers.

    This does not call authority repositories, refresh eligibility, retire grants,
    reconcile uncertain effects, or change any state in either database.
    """
    tables = snapshot.tables
    grants: dict[str, ApplicationAuthorization] = {}
    revisions: dict[str, dict[int, ApplicationAuthorization]] = {}
    steps: dict[str, dict[int, ApplicationStepReceipt]] = {}
    by_application: dict[str, list[ApplicationStepReceipt]] = {}
    operations: set[tuple[str, str]] = set()
    bindings: dict[tuple[str, int], EmployerDestinationBinding] = {}
    try:
        for row in tables["employer_destination_binding_revisions"].values():
            _require(time.monotonic() <= deadline)
            binding = EmployerDestinationBinding.model_validate(
                employer_payloads[("employer_destination_binding_revisions", str(row["id"]))]
            )
            bindings[(binding.id, binding.revision)] = binding
        for row in tables["application_authorizations"].values():
            _require(time.monotonic() <= deadline)
            grant = ApplicationAuthorization.model_validate(
                payloads[("application_authorizations", str(row["id"]))]
            )
            _require(
                (
                    grant.id,
                    grant.revision,
                    grant.status,
                    grant.context.application_id,
                    grant.context.profile_id,
                    grant.context.run_id,
                    grant.context.browser_session_id,
                    grant.context.fingerprint,
                )
                == (
                    row["id"],
                    row["revision"],
                    row["status"],
                    row["application_id"],
                    row["profile_id"],
                    row["run_id"],
                    row["browser_session_id"],
                    row["review_fingerprint"],
                )
            )
            _require(_date(row["created_at"]) == grant.issued_at)
            _require(_date(row["updated_at"]) == grant.updated_at)
            _require(_date(row["expires_at"]) == grant.request.expires_at)
            _context(snapshot, grant.context, bindings)
            grants[grant.id] = grant
        for row in tables["application_authorization_revisions"].values():
            _require(time.monotonic() <= deadline)
            value = ApplicationAuthorization.model_validate(
                payloads[("application_authorization_revisions", str(row["id"]))]
            )
            _require(
                (value.id, value.revision, value.status)
                == (row["authorization_id"], row["revision"], row["status"])
            )
            _require(1 <= value.revision <= 22)
            _require(_date(row["created_at"]) == value.updated_at)
            history = revisions.setdefault(value.id, {})
            _require(value.revision not in history)
            history[value.revision] = value
        _require(set(revisions) == set(grants))
        for grant_id, grant in grants.items():
            _require(time.monotonic() <= deadline)
            _chain(grant, revisions[grant_id])
        for row in tables["application_authorization_steps"].values():
            _require(time.monotonic() <= deadline)
            receipt = ApplicationStepReceipt.model_validate(
                payloads[("application_authorization_steps", str(row["id"]))]
            )
            grant = revisions[receipt.authorization_id][receipt.authorization_revision]
            head = grants[grant.id]
            _require(grant.status == "ACTIVE")
            _require(
                (
                    receipt.id,
                    receipt.authorization_id,
                    receipt.authorization_revision,
                    receipt.sequence,
                    receipt.plan.operation_key,
                    receipt.state,
                    grant.context.application_id,
                )
                == (
                    row["id"],
                    row["authorization_id"],
                    row["authorization_revision"],
                    row["sequence"],
                    row["operation_key"],
                    row["state"],
                    row["application_id"],
                )
            )
            _require(receipt.context_fingerprint == grant.effective_context.fingerprint)
            _require(_date(row["created_at"]) == receipt.issued_at)
            _require(_date(row["updated_at"]) == receipt.updated_at)
            _require(grant.issued_at <= receipt.issued_at < grant.request.expires_at)
            if head.status != "ACTIVE":
                _require(receipt.issued_at <= head.updated_at)
            if receipt.state == "ADMITTED":
                _require(receipt.updated_at == receipt.issued_at)
            _plan(receipt, grant)
            history_steps = steps.setdefault(grant.id, {})
            _require(receipt.sequence not in history_steps)
            history_steps[receipt.sequence] = receipt
            key = grant.context.application_id, receipt.plan.operation_key
            _require(key not in operations)
            operations.add(key)
            by_application.setdefault(grant.context.application_id, []).append(receipt)
        for grant_id, receipts in steps.items():
            _require(time.monotonic() <= deadline)
            grant = grants[grant_id]
            _require(len(receipts) <= grant.request.max_steps)
            _require(set(receipts) == set(range(1, len(receipts) + 1)))
            ordered = [receipts[index] for index in sorted(receipts)]
            _require(
                sum(r.plan.action is AuthorizedApplicationAction.NAVIGATE for r in ordered)
                <= grant.request.max_navigation_steps
            )
            _require(
                (ordered[-1].issued_at - ordered[0].issued_at).total_seconds()
                <= grant.request.max_run_seconds
            )
            for before, after in pairwise(ordered):
                _require(before.updated_at <= after.issued_at)
        validate_continuation_history(snapshot, revisions, steps, bindings, cipher, deadline)
        for receipts_list in by_application.values():
            _require(time.monotonic() <= deadline)
            unresolved = [
                r for r in receipts_list if r.state in {"ADMITTED", "DISPATCHING", "UNCERTAIN"}
            ]
            _require(len(unresolved) <= 1)
            if unresolved:
                _require(all(r.issued_at <= unresolved[0].issued_at for r in receipts_list))
    except (KeyError, TypeError, ValueError, OverflowError):
        raise RestoreHistoryError(UNAVAILABLE) from None
