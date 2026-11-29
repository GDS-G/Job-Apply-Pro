"""Real field selector, grant journal and internal permit; synthetic browser only."""

from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest

from job_apply_pro.browser.operation_permits import RuntimeOperationPermits
from job_apply_pro.domain.browser import (
    BrowserActionResult,
    BrowserAuthorityContext,
    BrowserSessionState,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.application_coordinator import ApplicationCoordinator
from job_apply_pro.services.application_field_driver import (
    ApplicationFieldDriver,
    exact_answer_match,
)
from job_apply_pro.services.field_bindings import ApplicationFieldBindingService
from job_apply_pro.storage.field_binding_repository import ApplicationFieldBindingRepository
from job_apply_pro.storage.knowledge_repository import CandidateKnowledgeRepository
from test_application_authorization import FixtureData, request
from test_application_authorization import fixture as fixture
from test_field_execution import _fixture_service


def setup(data: FixtureData) -> tuple[Any, ...]:
    repo, context, sessions = data
    old, browser, _ = _fixture_service(fingerprint="d" * 32)
    control = browser.observation.controls[0]
    assert control.locator is not None
    observed = browser.observation.model_copy(
        update={
            "page_type": "APPLICATION_FORM",
            "observed_at": utc_now(),
            "controls": [
                control.model_copy(
                    update={"locator": control.locator.model_copy(update={"exact": True})}
                )
            ],
            "authority_context": BrowserAuthorityContext(
                browser_context_id=context.browser_context_id,
                account_context_fingerprint=context.account_context_fingerprint,
                current_url_fingerprint=context.current_url_fingerprint,
            ),
        }
    )
    snapshot = browser.resume(context.browser_session_id).model_copy(
        update={
            "workflow_id": context.workflow_id,
            "profile_name": context.profile_name,
            "observation": observed,
            "state": BrowserSessionState.USER_TAKEOVER,
        }
    )
    run = old._supervised.get("run")
    assert run is not None
    run = run.model_copy(
        update={
            "id": context.run_id,
            "workflow_id": context.workflow_id,
            "browser_session_id": context.browser_session_id,
            "page_fingerprint": "d" * 32,
        }
    )
    runtime = Mock()
    runtime.current = snapshot
    runtime.effects = 0
    runtime.permits = RuntimeOperationPermits()
    runtime.observe.side_effect = lambda _id: runtime.current

    def resume(_id: str) -> Any:
        runtime.current = runtime.current.model_copy(update={"state": BrowserSessionState.ACTIVE})
        return runtime.current

    def takeover(_id: str) -> Any:
        runtime.current = runtime.current.model_copy(
            update={"state": BrowserSessionState.USER_TAKEOVER}
        )
        return runtime.current

    runtime.resume.side_effect = resume
    runtime.takeover.side_effect = takeover
    runtime.prepare_operation.side_effect = lambda _id, action, authority: runtime.permits.issue(
        runtime.current, action, authority
    )

    def execute(_id: str, action: Any, permit: Any) -> BrowserActionResult:
        runtime.permits.consume(permit, runtime.current, action)
        runtime.effects += 1
        return BrowserActionResult(
            id=str(uuid4()),
            session_id=_id,
            sequence=runtime.effects,
            action=action,
            verified=True,
            attempts=1,
            observation=runtime.current.observation,
            created_at=utc_now(),
        )

    runtime.execute_permitted_action.side_effect = execute
    service = Mock(repository=repo, cipher=old._cipher, browser=runtime)
    service.supervised.get.return_value = run
    service.refresh.return_value = context
    db = sessions()
    knowledge = CandidateKnowledgeRepository(db)
    bindings = ApplicationFieldBindingService(
        knowledge, ApplicationFieldBindingRepository(db), old._cipher
    )
    driver = ApplicationFieldDriver(service, knowledge, bindings, enabled=True)
    grant = repo.create(context, request(context), utc_now())
    return driver, grant, runtime, service, db


def test_real_selector_and_one_use_permit_fill_once_then_hold(fixture: FixtureData) -> None:
    driver, grant, runtime, _, db = setup(fixture)
    try:
        result = ApplicationCoordinator(fixture[0], driver).run(grant.id, 1)
        assert result.verified_steps == runtime.effects == 1
        assert result.status == "REVIEW_REQUIRED"
        assert result.reason == "UNSUPPORTED_CONTROL"
        assert runtime.current.state is BrowserSessionState.USER_TAKEOVER
        assert fixture[0].list_steps(grant.id)[0].state == "VERIFIED"
        assert "private-answer-value" not in fixture[0].list_steps(grant.id)[0].model_dump_json()
        again = ApplicationCoordinator(fixture[0], driver).run(grant.id, 1)
        assert again.verified_steps == 0 and runtime.effects == 1
    finally:
        db.close()


@pytest.mark.parametrize(
    "change,hold",
    [
        ("login", "LOGIN"),
        ("challenge", "CHALLENGE"),
        ("legal", "LEGAL_REVIEW"),
        ("question", "UNKNOWN_QUESTION"),
        ("secret", "UNKNOWN_QUESTION"),
        ("duplicate", "NOT_READY"),
        ("hidden", "UNSUPPORTED_CONTROL"),
    ],
)
def test_real_selector_holds_without_effect(fixture: FixtureData, change: str, hold: str) -> None:
    driver, grant, runtime, _, db = setup(fixture)
    observed = runtime.current.observation
    control = observed.controls[0]
    if change in {"login", "challenge"}:
        observed = observed.model_copy(
            update={"page_type": "LOGIN" if change == "login" else "CAPTCHA"}
        )
    elif change == "duplicate":
        observed = observed.model_copy(update={"controls": [control, control]})
    elif change == "hidden":
        observed = observed.model_copy(
            update={"controls": [control.model_copy(update={"visible": False})]}
        )
    else:
        updates = (
            {"legal_attestation": True}
            if change == "legal"
            else {
                "label": "Social security number"
                if change == "secret"
                else "Tell us your unreviewed story"
            }
        )
        observed = observed.model_copy(update={"controls": [control.model_copy(update=updates)]})
    runtime.current = runtime.current.model_copy(update={"observation": observed})
    try:
        report = ApplicationCoordinator(fixture[0], driver).run(grant.id, 1)
        assert report.reason == hold and runtime.effects == 0
        assert not fixture[0].list_steps(grant.id)
    finally:
        db.close()


@pytest.mark.parametrize("change", ["revoke", "answer", "context", "url", "action"])
def test_changes_during_resume_are_rechecked_before_effect(
    fixture: FixtureData, change: str
) -> None:
    driver, grant, runtime, service, db = setup(fixture)
    original = runtime.resume.side_effect

    def resume(session_id: str) -> Any:
        snapshot = original(session_id)
        if change == "revoke":
            fixture[0].retire(grant.id, 1, "REVOKED", utc_now())
        elif change == "context":
            service.refresh.return_value = grant.context.model_copy(
                update={"source_fingerprint": "0" * 64}
            )
        elif change in {"url", "answer", "action"}:
            observed = snapshot.observation
            if change == "url":
                observed = observed.model_copy(
                    update={
                        "authority_context": observed.authority_context.model_copy(
                            update={"current_url_fingerprint": "0" * 64}
                        )
                    }
                )
            elif change == "answer":
                service.refresh.return_value = grant.context.model_copy(update={"answers": ()})
            else:
                observed = observed.model_copy(update={"controls": []})
            runtime.current = snapshot.model_copy(update={"observation": observed})
        return runtime.current

    runtime.resume.side_effect = resume
    try:
        result = ApplicationCoordinator(fixture[0], driver).run(grant.id, 1)
        assert result.status == "UNCERTAIN" and runtime.effects == 0
        assert fixture[0].list_steps(grant.id)[0].state == "UNCERTAIN"
    finally:
        db.close()


@pytest.mark.parametrize("label", ["Email", " email address ", "E-mail"])
def test_exact_canonical_aliases(fixture: FixtureData, label: str) -> None:
    _, browser, _ = _fixture_service()
    assert exact_answer_match(
        fixture[1].answers[0], browser.observation.controls[0].model_copy(update={"label": label})
    )


@pytest.mark.parametrize(
    "label",
    [
        "Do not email me",
        "Alternate employer email",
        "Password",
        "Email password",
        "Social security number",
    ],
)
def test_substrings_and_secret_fields_never_match(fixture: FixtureData, label: str) -> None:
    _, browser, _ = _fixture_service()
    assert not exact_answer_match(
        fixture[1].answers[0], browser.observation.controls[0].model_copy(update={"label": label})
    )


def test_canonical_answer_without_question_uses_exact_label_only(fixture: FixtureData) -> None:
    from job_apply_pro.domain.applications import ApplicationFieldBindingPreviewRequest
    from job_apply_pro.services.field_execution import ApplicationFieldExecutionService
    from job_apply_pro.storage.application_authorization_context import answer_pin
    from job_apply_pro.storage.models import ApplicationAnswerRow

    repo, context, sessions = fixture
    with sessions() as db:
        row = db.get(ApplicationAnswerRow, context.answers[0].answer_id)
        assert row
        row.encrypted_question = None
        db.commit()
        assert (
            answer_pin(row, repo._cipher).question_fingerprint
            != context.answers[0].question_fingerprint
        )
        knowledge = CandidateKnowledgeRepository(db)
        binding = ApplicationFieldBindingService(
            knowledge, ApplicationFieldBindingRepository(db), repo._cipher
        )
        field_service, browser, _ = _fixture_service()
        run = field_service._supervised.get("run")
        assert run is not None
        control = browser.observation.controls[0]
        preview = binding.preview(
            ApplicationFieldBindingPreviewRequest(
                application_answer_id=row.id,
                observed_field=ApplicationFieldExecutionService._observed_field(run, control),
            )
        )
        assert preview.compatible and preview.canonical_field == "email"
