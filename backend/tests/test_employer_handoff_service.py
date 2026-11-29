from typing import Any
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from job_apply_pro.domain.browser import BrowserPrivateContext, BrowserSessionState
from job_apply_pro.domain.employer_handoff import (
    EmployerBindingApproval,
    EmployerBindingRevocation,
    EmployerIdentityReviewRequest,
)
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.security.keys import StaticKeyProvider
from job_apply_pro.services.employer_handoff import EmployerHandoffService, EmployerReviewError
from test_application_routing import observation
from test_employer_handoff_repository import setup


def service_fixture(session: Session) -> tuple[Any, ...]:
    repo, admission, record = setup(session)
    repo.reserve_target(admission.id, record)
    repo.finish_admission(admission.id, launched=True)
    admission = repo.admission(admission.id)
    private = BrowserPrivateContext(
        browser_context_id="x" * 43,
        target_fingerprint=admission.target.fingerprint,
        account_context_fingerprint="c" * 64,
        current_url_fingerprint="a" * 64,
    )
    observed = observation(
        url=admission.target.display_url, page_type="APPLICATION_FORM"
    ).model_copy(update={"private_context": private, "origin": admission.target.origin})
    record = record.model_copy(
        update={"state": BrowserSessionState.USER_TAKEOVER, "observation": observed}
    )
    browser = Mock()
    browser.get_session.return_value = record
    browser.observe.return_value = record
    supervised = Mock()
    supervised.get.return_value = Mock(
        id="target-run",
        state="AWAITING_USER",
        browser_session_id=record.id,
        workflow_id=admission.context.workflow_id,
        page_fingerprint=observed.page_fingerprint,
    )
    readiness = Mock()
    knowledge = Mock()
    service = EmployerHandoffService(
        repo,
        readiness,
        knowledge,
        browser,
        supervised,
        SensitiveDataCipher(StaticKeyProvider(b"e" * 32)),
    )
    object.__setattr__(service, "source_context", Mock(return_value=admission.context))
    request = EmployerIdentityReviewRequest(
        run_id="target-run",
        expected_page_fingerprint=observed.page_fingerprint,
        evidence_kind="EXPLICIT_REVIEW",
        employer="Example Employer",
        title="Engineer",
        job_identifier="42",
    )
    return service, repo, admission, browser, request


def test_explicit_destination_identity_requires_fresh_native_approval_and_can_revoke(
    session: Session,
) -> None:
    service, _repo, admission, browser, request = service_fixture(session)
    prepared = service.preview_binding("app", admission.id, request)
    assert prepared.status == "PREPARED"
    with pytest.raises(EmployerReviewError, match="active exact"):
        service.require_current_binding(prepared.id, prepared.revision)
    approved = service.approve_binding(
        "app",
        prepared.id,
        EmployerBindingApproval(
            expected_revision=prepared.revision,
            expected_review_fingerprint=prepared.review_fingerprint,
            confirmation_phrase="BIND REVIEWED EMPLOYER JOB",
        ),
    )
    assert approved.status == "ACTIVE" and approved.revision == 2
    assert service.require_current_binding(approved.id, 2) == approved
    revoked = service.revoke_binding(
        "app",
        approved.id,
        EmployerBindingRevocation(
            expected_revision=2, confirmation_phrase="REVOKE EMPLOYER JOB BINDING"
        ),
    )
    assert revoked.status == "REVOKED" and revoked.revision == 3
    with pytest.raises(EmployerReviewError):
        service.require_current_binding(approved.id, 2)
    assert not browser.execute_action.called


@pytest.mark.parametrize("change", ["account", "context", "url", "origin", "document", "page"])
def test_changed_destination_or_source_rejects_approval(session: Session, change: str) -> None:
    service, _, admission, browser, request = service_fixture(session)
    prepared = service.preview_binding("app", admission.id, request)
    record = browser.observe.return_value
    observed = record.observation
    if change == "document":
        service.source_context.return_value = admission.context.model_copy(
            update={"document_sha256": "e" * 64}
        )
    elif change in {"page", "origin"}:
        observed = observed.model_copy(
            update={"page_fingerprint" if change == "page" else "origin": "different"}
        )
    else:
        key = {
            "account": "account_context_fingerprint",
            "context": "browser_context_id",
            "url": "current_url_fingerprint",
        }[change]
        private = observed.private_context.model_copy(
            update={key: "f" * (43 if change == "context" else 64)}
        )
        observed = observed.model_copy(update={"private_context": private})
    browser.observe.return_value = record.model_copy(update={"observation": observed})
    with pytest.raises(EmployerReviewError):
        service.approve_binding(
            "app",
            prepared.id,
            EmployerBindingApproval(
                expected_revision=prepared.revision,
                expected_review_fingerprint=prepared.review_fingerprint,
                confirmation_phrase="BIND REVIEWED EMPLOYER JOB",
            ),
        )


def test_structured_identity_cannot_be_guessed_or_partially_matched(session: Session) -> None:
    service, _, admission, browser, request = service_fixture(session)
    structured = request.model_copy(update={"evidence_kind": "STRUCTURED_POSTING"})
    with pytest.raises(EmployerReviewError, match="structured"):
        service.preview_binding("app", admission.id, structured)
    from job_apply_pro.domain.browser import BrowserStructuredJobPosting

    record = browser.observe.return_value
    observed = record.observation.model_copy(
        update={
            "structured_job_postings_complete": True,
            "structured_job_postings": [
                BrowserStructuredJobPosting(
                    title="Engineer",
                    employer="Example Employer",
                    identifier="42",
                    description="Fixture job description",
                )
            ],
        }
    )
    browser.observe.return_value = record.model_copy(update={"observation": observed})
    assert service.preview_binding("app", admission.id, structured).status == "PREPARED"
    with pytest.raises(EmployerReviewError):
        service.preview_binding(
            "app", admission.id, structured.model_copy(update={"job_identifier": "43"})
        )


def test_cross_application_binding_is_rejected(session: Session) -> None:
    service, _, admission, _, request = service_fixture(session)
    with pytest.raises(EmployerReviewError, match="another application"):
        service.preview_binding("other", admission.id, request)


@pytest.mark.parametrize("change", ["account", "context", "url", "document"])
def test_active_binding_is_not_sufficient_after_freshness_changes(
    session: Session, change: str
) -> None:
    service, _, admission, browser, request = service_fixture(session)
    prepared = service.preview_binding("app", admission.id, request)
    approved = service.approve_binding(
        "app",
        prepared.id,
        EmployerBindingApproval(
            expected_revision=1,
            expected_review_fingerprint=prepared.review_fingerprint,
            confirmation_phrase="BIND REVIEWED EMPLOYER JOB",
        ),
    )
    record = browser.observe.return_value
    if change == "document":
        service.source_context.return_value = admission.context.model_copy(
            update={"claims_fingerprint": "changed"}
        )
    else:
        key = {
            "account": "account_context_fingerprint",
            "context": "browser_context_id",
            "url": "current_url_fingerprint",
        }[change]
        private = record.observation.private_context.model_copy(
            update={key: "f" * (43 if change == "context" else 64)}
        )
        browser.observe.return_value = record.model_copy(
            update={
                "observation": record.observation.model_copy(update={"private_context": private})
            }
        )
    with pytest.raises(EmployerReviewError):
        service.require_current_binding(approved.id, approved.revision)


def real_context_service(session: Session) -> tuple[Any, ...]:
    repo, _admission, _ = setup(session)
    readiness, knowledge, browser, supervised = Mock(), Mock(), Mock(), Mock()
    source = Mock(
        capture=Mock(
            run_id="source-run",
            browser_session_id="source-session",
            workflow_id="inspection-workflow",
            page_fingerprint="source-page",
        )
    )
    ready = Mock(
        supported=True,
        status="READY",
        source=source,
        source_fingerprint="source-fp",
        application_id="app",
        job_id="job",
        profile_id="profile",
        workflow_id="imported-workflow",
        evidence_claims=[],
    )
    ready.requirements_review.model_dump.return_value = {"revision": 1}
    ready.qualification_review.model_dump.return_value = {"revision": 1}
    ready.selection_review.model_dump.return_value = {"revision": 1}
    ready.selection_review.document_version_id = "doc-v1"
    readiness.snapshot.return_value = ready
    supervised.get.return_value = Mock(
        id="source-run",
        browser_session_id="source-session",
        workflow_id="inspection-workflow",
        page_fingerprint="source-page",
    )
    knowledge.get_version_record.return_value = Mock(
        id="doc-v1", document_id="doc", sha256="d" * 64
    )
    knowledge.get_document.return_value = Mock(archived=False, profile_id="profile")
    service = EmployerHandoffService(
        repo,
        readiness,
        knowledge,
        browser,
        supervised,
        SensitiveDataCipher(StaticKeyProvider(b"e" * 32)),
    )
    return service, ready, knowledge, supervised


def test_captured_source_links_imported_application_without_equating_workflows(
    session: Session,
) -> None:
    service, _, _, _ = real_context_service(session)
    context = service.source_context("app", "source-run")
    assert context.workflow_id == "imported-workflow"
    assert context.source_workflow_id == "inspection-workflow"


@pytest.mark.parametrize(
    "changed", ["run", "session", "workflow", "page", "profile", "archived", "ready"]
)
def test_source_context_rejects_changed_capture_candidate_or_document(
    session: Session, changed: str
) -> None:
    service, ready, knowledge, supervised = real_context_service(session)
    if changed == "profile":
        knowledge.get_document.return_value.profile_id = "other"
    elif changed == "archived":
        knowledge.get_document.return_value.archived = True
    elif changed == "ready":
        ready.status = "STALE"
    else:
        attr = {
            "run": "id",
            "session": "browser_session_id",
            "workflow": "workflow_id",
            "page": "page_fingerprint",
        }[changed]
        setattr(supervised.get.return_value, attr, "changed")
    with pytest.raises(EmployerReviewError):
        service.source_context("app", "source-run")


def test_unknown_source_cannot_link_a_different_workflow(session: Session) -> None:
    service, ready, _, _ = real_context_service(session)
    ready.source.capture = None
    with pytest.raises(EmployerReviewError, match="another workflow"):
        service.source_context("app", "source-run")


def test_captcha_or_other_intervention_run_cannot_be_bound(session: Session) -> None:
    service, _, admission, _, request = service_fixture(session)
    service._supervised.get.return_value.state = "INTERVENTION_REQUIRED"
    with pytest.raises(EmployerReviewError):
        service.preview_binding("app", admission.id, request)


def test_active_runtime_binding_validation_does_not_relax_native_review(session: Session) -> None:
    service, _, admission, browser, request = service_fixture(session)
    prepared = service.preview_binding("app", admission.id, request)
    active = service.approve_binding(
        "app",
        prepared.id,
        EmployerBindingApproval(
            expected_revision=1,
            expected_review_fingerprint=prepared.review_fingerprint,
            confirmation_phrase="BIND REVIEWED EMPLOYER JOB",
        ),
    )
    current = browser.observe.return_value.model_copy(update={"state": BrowserSessionState.ACTIVE})
    browser.get_session.return_value = current
    assert service.validate_operation_binding(active.id, active.revision, current) == active
    with pytest.raises(EmployerReviewError, match="user-review"):
        service.require_current_binding(active.id, active.revision)
    with pytest.raises(EmployerReviewError):
        service.validate_operation_binding(active.id, 99, current)


def continuation_fixture(session: Session) -> tuple[Any, ...]:
    from uuid import uuid4

    from job_apply_pro.browser.native_application_operations import build_navigation_action
    from job_apply_pro.browser.operation_permits import (
        RuntimeOperationScope,
        WorkerOperationScope,
        action_fingerprint,
    )
    from job_apply_pro.domain.browser import BrowserActionResult
    from job_apply_pro.domain.workflow import utc_now
    from test_application_routing import field, next_button

    service, repo, admission, browser, request = service_fixture(session)
    prepared = service.preview_binding("app", admission.id, request)
    before = service.approve_binding(
        "app",
        prepared.id,
        EmployerBindingApproval(
            expected_revision=1,
            expected_review_fingerprint=prepared.review_fingerprint,
            confirmation_phrase="BIND REVIEWED EMPLOYER JOB",
        ),
    )
    record = browser.observe.return_value
    observed = record.observation
    start = observation(
        url=observed.url,
        page_type="APPLICATION_FORM",
        controls=[field(required=False), next_button()],
    )
    action = build_navigation_action(start, "next")
    after = observation(
        url=observed.url + "/questions",
        page_type="QUESTIONNAIRE",
        controls=[field(label="Preferred schedule", required=False), next_button()],
    )
    after = after.model_copy(
        update={
            "page_fingerprint": "next-page",
            "private_context": observed.private_context.model_copy(
                update={"current_url_fingerprint": "f" * 64}
            ),
        }
    )
    result = BrowserActionResult(
        id=str(uuid4()),
        session_id=record.id,
        sequence=1,
        action=action,
        verified=True,
        attempts=1,
        observation=after,
        error=None,
        created_at=utc_now(),
    )
    receipt = WorkerOperationScope(
        nonce="n" * 43,
        expires_at=utc_now().timestamp() + 30,
        session_id=record.id,
        workflow_id=record.workflow_id,
        engine="chromium",
        profile_name=record.profile_name,
        allowed_origins=(observed.origin,),
        browser_context_id=before.browser_context_id,
        account_context_fingerprint=before.account_context_fingerprint,
        current_url_fingerprint=before.destination_url_fingerprint,
        page_fingerprint=start.page_fingerprint,
        action_fingerprint=action_fingerprint(action),
        authority=RuntimeOperationScope(
            operation_id=str(uuid4()),
            application_id="app",
            run_id=before.run_id,
            control_key="next",
            source_authority_fingerprint="e" * 64,
            employer_binding_id=before.id,
            employer_binding_revision=before.revision,
        ),
    )
    browser.consume_confirmed_operation.return_value = receipt
    browser.list_actions.return_value = [result]
    browser.observe.return_value = record.model_copy(update={"observation": after})
    return service, repo, before, browser, result


def test_exact_verified_next_updates_only_continuation_and_preserves_identity(
    session: Session,
) -> None:
    service, repo, before, _browser, result = continuation_fixture(session)
    updated = service.continue_after_native_navigation(before, result)
    assert updated.revision == before.revision + 1
    assert updated.context == before.context and updated.identity == before.identity
    assert updated.destination_url_fingerprint == "f" * 64
    assert updated.continuation is not None
    assert updated.continuation.browser_action_id == result.id
    assert updated.continuation.from_url_fingerprint == before.destination_url_fingerprint
    assert repo.binding(before.id) == updated
    with pytest.raises(EmployerReviewError):
        service.continue_after_native_navigation(before, result)


@pytest.mark.parametrize(
    "change",
    [
        "unverified",
        "error",
        "account",
        "url_after",
        "other_binding",
        "source",
        "identity",
        "missing_action",
    ],
)
def test_next_continuation_fails_closed_without_new_exact_proof(
    session: Session, change: str
) -> None:
    from job_apply_pro.domain.browser import BrowserStructuredJobPosting

    service, repo, before, browser, result = continuation_fixture(session)
    if change in {"unverified", "error"}:
        result = result.model_copy(
            update={"verified": False} if change == "unverified" else {"error": "failed"}
        )
    elif change == "account":
        result = result.model_copy(
            update={
                "observation": result.observation.model_copy(
                    update={
                        "private_context": result.observation.private_context.model_copy(
                            update={"account_context_fingerprint": "f" * 64}
                        )
                    }
                )
            }
        )
    elif change == "url_after":
        browser.observe.return_value = browser.observe.return_value.model_copy(
            update={
                "observation": result.observation.model_copy(
                    update={
                        "private_context": result.observation.private_context.model_copy(
                            update={"current_url_fingerprint": "b" * 64}
                        )
                    }
                )
            }
        )
    elif change == "other_binding":
        receipt = browser.consume_confirmed_operation.return_value
        browser.consume_confirmed_operation.return_value = receipt.model_copy(
            update={
                "authority": receipt.authority.model_copy(update={"employer_binding_revision": 99})
            }
        )
    elif change == "source":
        service.source_context.return_value = before.context.model_copy(
            update={"document_sha256": "f" * 64}
        )
    elif change == "missing_action":
        browser.list_actions.return_value = []
    else:
        observed = result.observation.model_copy(
            update={
                "structured_job_postings_complete": True,
                "structured_job_postings": [
                    BrowserStructuredJobPosting(
                        title="Different job",
                        employer="Other employer",
                        identifier="999",
                        description="Changed role",
                    )
                ],
            }
        )
        result = result.model_copy(update={"observation": observed})
        browser.list_actions.return_value = [result]
        browser.observe.return_value = browser.observe.return_value.model_copy(
            update={"observation": observed}
        )
    with pytest.raises(EmployerReviewError):
        service.continue_after_native_navigation(before, result)
    assert repo.binding(before.id) == before
