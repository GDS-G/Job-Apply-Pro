"""Restore authenticates native Next history without reactivating or modifying authority."""

import sqlite3
from contextlib import closing
from datetime import timedelta
from typing import Literal

import pytest
from sqlalchemy.orm import sessionmaker

from job_apply_pro.browser.native_application_operations import build_navigation_action
from job_apply_pro.browser.operation_permits import action_fingerprint
from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorization,
    ApplicationNavigationContinuation,
    ApplicationStepPlan,
    authority_fingerprint,
)
from job_apply_pro.domain.browser import BrowserAuthorityContext
from job_apply_pro.domain.external_effects import ExternalEffectKind, ExternalEffectStatus
from job_apply_pro.services.application_coordinator import ApplicationEffectEvidence
from job_apply_pro.services.external_effects import ExternalEffectService
from job_apply_pro.storage.application_authorization_repository import (
    ApplicationAuthorizationRepository,
)
from job_apply_pro.storage.external_effect_repository import ExternalEffectRepository
from job_apply_pro.storage.models import BrowserActionRow, BrowserSessionRow
from job_apply_pro.storage.restore_history_repository import RestoreHistoryError
from test_application_restore_history import rewrite, seed
from test_application_routing import field, next_button, observation
from test_forward_restore_history import _HistoryRestore
from test_forward_restore_history import history as history
from test_restore_history_portal_documents import _admit
from test_restore_history_portal_documents import graph as graph


def seed_next(
    graph: _HistoryRestore,
) -> tuple[ApplicationAuthorizationRepository, ApplicationAuthorization]:
    repo, grant = seed(graph)
    context = grant.context
    at = grant.updated_at + timedelta(seconds=1)
    before = observation(
        url=context.origin + "/jobs/view/123/",
        page_type="APPLICATION_FORM",
        controls=[field(required=False), next_button()],
    ).model_copy(
        update={
            "page_fingerprint": "1" * 32,
            "observed_at": at,
        }
    )
    action = build_navigation_action(before, "next")
    after = observation(
        url=context.origin + "/jobs/view/123/?step=2",
        page_type="QUESTIONNAIRE",
        controls=[field(label="Email", required=False), next_button()],
    ).model_copy(
        update={
            "page_fingerprint": "2" * 32,
            "observed_at": at + timedelta(seconds=2),
            "authority_context": BrowserAuthorityContext(
                browser_context_id=context.browser_context_id,
                account_context_fingerprint=context.account_context_fingerprint,
                current_url_fingerprint="f" * 64,
            ),
        }
    )
    receipt = repo.admit(
        grant.id,
        grant.revision,
        context,
        ApplicationStepPlan(
            action="NAVIGATE",
            page_fingerprint=before.page_fingerprint,
            plan_fingerprint="8" * 64,
            control_key="next",
        ),
        at,
    )
    repo.claim(receipt.id, context, at)
    with graph.session() as session:
        sessions = sessionmaker(bind=session.get_bind(), expire_on_commit=False)
    effects = ExternalEffectService(ExternalEffectRepository(sessions), graph.cipher)
    operation = effects.admit(
        effect_key=f"authorized-browser:{receipt.id}",
        kind=ExternalEffectKind.BROWSER_ACTION,
        subject_type="browser_session",
        subject_id=context.browser_session_id,
        actor="browser-runtime",
        request=action.model_dump(mode="json"),
        now=at + timedelta(seconds=1),
    ).operation
    attempt = effects.prepare_attempt(
        operation.id,
        provider="playwright",
        target_code="CLICK",
        native_key=f"authorized-browser:{receipt.id}",
        request=action.model_dump(mode="json"),
        now=at + timedelta(seconds=1),
    )
    effects.begin_dispatch(operation.id, attempt.id, now=at + timedelta(seconds=1))
    with graph.session() as session:
        session.add(
            BrowserActionRow(
                id=attempt.id,
                session_id=context.browser_session_id,
                sequence=1,
                action_json=action.model_dump(mode="json"),
                verified=True,
                attempts=1,
                observation_json=after.model_dump(mode="json"),
                error=None,
                created_at=at + timedelta(seconds=2),
            )
        )
        browser = session.get(BrowserSessionRow, context.browser_session_id)
        assert browser is not None
        browser.last_observation_json = after.model_dump(mode="json")
        session.commit()
    effects.finish(
        operation.id,
        attempt.id,
        status=ExternalEffectStatus.CONFIRMED,
        result_reference=f"browser-action:{attempt.id}",
        result={"verified": True, "page_fingerprint": after.page_fingerprint},
        now=at + timedelta(seconds=3),
    )
    evidence = ApplicationEffectEvidence(
        receipt_id=receipt.id,
        application_id=context.application_id,
        run_id=context.run_id,
        browser_session_id=context.browser_session_id,
        operation_key=receipt.plan.operation_key,
        page_fingerprint_before=before.page_fingerprint,
        page_fingerprint_after=after.page_fingerprint,
        execution_id=attempt.id,
        action_fingerprint=action_fingerprint(action),
        verified=True,
    )
    repo.finish(
        receipt.id,
        "VERIFIED",
        at + timedelta(seconds=3),
        authority_fingerprint(evidence.model_dump(mode="json")),
    )
    link = ApplicationNavigationContinuation(
        prior_revision=1,
        receipt_id=receipt.id,
        browser_action_id=attempt.id,
        action_fingerprint=action_fingerprint(action),
        from_context_fingerprint=context.fingerprint,
        from_page_fingerprint=before.page_fingerprint,
        to_page_fingerprint=after.page_fingerprint,
        current_url_fingerprint="f" * 64,
    )
    return repo, repo.continue_navigation(grant.id, 1, link, at + timedelta(seconds=4))


@pytest.mark.parametrize("status", ["ACTIVE", "REVOKED", "COMPLETED"])
def test_derived_history_restores_without_mutation(
    graph: _HistoryRestore, status: Literal["ACTIVE", "REVOKED", "COMPLETED"]
) -> None:
    repo, head = seed_next(graph)
    if status != "ACTIVE":
        head = repo.retire(head.id, head.revision, status, head.updated_at + timedelta(seconds=1))
    before = graph.database.read_bytes()
    _admit(graph)
    assert graph.database.read_bytes() == before
    assert repo.get(head.id) == head
    assert repo.list_steps(head.id)[0].authorization_revision == 1


@pytest.mark.parametrize(
    "change",
    [
        "missing_action",
        "missing_attempt",
        "missing_revision",
        "receipt_hash",
        "action_hash",
        "url",
        "context",
        "binding",
        "effect_status",
        "attempt_count",
        "future_receipt",
        "claim",
        "native_key",
    ],
)
def test_continuation_restore_requires_exact_historical_closure(
    graph: _HistoryRestore, change: str
) -> None:
    _repo, head = seed_next(graph)
    _admit(graph)
    link = head.continuations[-1]
    if change in {"action_hash", "url", "context", "binding"}:
        payload = link.model_dump(mode="json")
        key = {
            "action_hash": "action_fingerprint",
            "url": "current_url_fingerprint",
            "context": "from_context_fingerprint",
            "binding": "destination_binding_revision",
        }[change]
        payload[key] = 4 if change == "binding" else "0" * 64
        rewrite(graph, "application_authorizations", {"continuations": [payload]})
        rewrite(
            graph, "application_authorization_revisions", {"continuations": [payload]}, revision=2
        )
    elif change == "receipt_hash":
        rewrite(graph, "application_authorization_steps", {"result_fingerprint": "0" * 64})
    else:
        with closing(sqlite3.connect(graph.database)) as db, db:
            if change == "missing_action":
                db.execute("DELETE FROM browser_actions WHERE id=?", (link.browser_action_id,))
            elif change == "missing_attempt":
                db.execute(
                    "DELETE FROM external_effect_attempts WHERE id=?", (link.browser_action_id,)
                )
            elif change == "missing_revision":
                db.execute("DELETE FROM application_authorization_revisions WHERE revision=1")
            elif change == "effect_status":
                db.execute(
                    "UPDATE external_effect_attempts SET status='FAILED' WHERE id=?",
                    (link.browser_action_id,),
                )
            elif change == "attempt_count":
                db.execute(
                    "UPDATE browser_actions SET attempts=2 WHERE id=?", (link.browser_action_id,)
                )
            elif change == "claim":
                db.execute("UPDATE external_effect_operations SET claim_fingerprint=?", ("0" * 64,))
            elif change == "native_key":
                db.execute(
                    "UPDATE external_effect_attempts SET native_key_fingerprint=?", ("0" * 64,)
                )
            else:
                db.execute(
                    "UPDATE application_authorization_steps "
                    "SET authorization_revision=2 WHERE id=?",
                    (link.receipt_id,),
                )
    with pytest.raises(RestoreHistoryError):
        _admit(graph)
