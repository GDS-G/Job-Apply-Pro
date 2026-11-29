"""Changed-URL native Next uses one grant, exact permits and immutable encrypted pins."""

from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from job_apply_pro.browser.native_application_operations import (
    NativeNavigationProof,
    verify_navigation,
)
from job_apply_pro.domain.application_authorization import ApplicationAuthorization
from job_apply_pro.domain.browser import (
    BrowserActionResult,
    BrowserAuthorityContext,
    BrowserObservedControl,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.application_coordinator import ApplicationCoordinator
from job_apply_pro.storage.application_authorization_repository import (
    ApplicationAuthorizationConflictError,
)
from job_apply_pro.storage.models import BrowserSessionRow
from test_application_authorization import FixtureData
from test_application_authorization import fixture as fixture
from test_application_field_driver import setup
from test_application_routing import field, next_button


def native(data: FixtureData) -> tuple[Any, ...]:
    driver, grant, runtime, service, db = setup(data)
    _repo, context, sessions = data
    runtime.pending = {}
    runtime.actions = []
    runtime.navigation_count = 0
    runtime.mutate = None

    def controls(index: int) -> list[BrowserObservedControl]:
        return [
            BrowserObservedControl.model_validate(value)
            for value in (
                [next_button(label="Submit application", control_key="submit", type="submit")]
                if index == 3
                else [field(label="Email", control_key="email", required=False), next_button()]
            )
        ]

    def page(index: int) -> Any:
        observation = runtime.current.observation
        return observation.model_copy(
            update={
                "url": f"https://www.linkedin.com/jobs/view/123/?step={index}",
                "page_fingerprint": f"{index + 1:032x}",
                "page_type": "SUBMISSION_REVIEW" if index == 3 else "APPLICATION_FORM",
                "controls": controls(index),
                "observed_at": utc_now(),
                "headings": [
                    type(observation.headings[0])(level=1, text=f"Application step {index}")
                ]
                if observation.headings
                else [],
                "authority_context": BrowserAuthorityContext(
                    browser_context_id=context.browser_context_id,
                    account_context_fingerprint=context.account_context_fingerprint,
                    current_url_fingerprint=f"{index + 7:064x}",
                ),
            }
        )

    # Real native stage verification needs a structural change independent of entered values.
    from job_apply_pro.domain.browser import BrowserHeading

    runtime.current = runtime.current.model_copy(
        update={
            "observation": runtime.current.observation.model_copy(
                update={"headings": [BrowserHeading(level=1, text="Application step 0")]}
            )
        }
    )
    initial = page(0).model_copy(
        update={"authority_context": runtime.current.observation.authority_context}
    )
    runtime.current = runtime.current.model_copy(update={"observation": initial})

    def refresh(current: ApplicationAuthorization, *, observed: Any = None) -> Any:
        seen = (observed or runtime.current).observation
        return context.model_copy(
            update={
                "current_url_fingerprint": seen.authority_context.current_url_fingerprint,
                "account_context_fingerprint": seen.authority_context.account_context_fingerprint,
            }
        )

    service.refresh.side_effect = refresh

    def execute(session_id: str, action: Any, permit: Any) -> BrowserActionResult:
        scope = runtime.permits.consume(permit, runtime.current, action)
        runtime.effects += 1
        if action.kind.value == "CLICK":
            runtime.navigation_count += 1
            after = page(runtime.navigation_count)
            assert verify_navigation(
                NativeNavigationProof.model_validate_json(action.verification.value), after
            )
        else:
            after = runtime.current.observation
        if runtime.mutate is not None:
            after, scope = runtime.mutate(after, scope)
        runtime.current = runtime.current.model_copy(update={"observation": after})
        with sessions() as session:
            row = session.get(BrowserSessionRow, context.browser_session_id)
            assert row is not None
            row.last_observation_json = after.model_dump(mode="json")
            session.commit()
        result = BrowserActionResult(
            id=str(uuid4()),
            session_id=session_id,
            sequence=runtime.effects,
            action=action,
            verified=True,
            attempts=1,
            observation=after,
            created_at=utc_now(),
        )
        runtime.actions.append(result)
        runtime.pending[result.id] = (result, scope)
        return result

    def consume(result: BrowserActionResult) -> Any:
        saved, scope = runtime.pending.pop(result.id)
        if result != saved:
            raise ValueError("Changed operation result")
        return scope

    runtime.execute_permitted_action.side_effect = execute
    runtime.consume_confirmed_operation.side_effect = consume
    runtime.list_actions.side_effect = lambda _id: runtime.actions
    return driver, grant, runtime, service, db


def test_one_grant_crosses_three_urls_and_keeps_original_review(fixture: FixtureData) -> None:
    driver, grant, runtime, _service, db = native(fixture)
    try:
        report = ApplicationCoordinator(fixture[0], driver).run(grant.id, 1)
        assert report.reason == "FINAL_REVIEW", report
        assert report.verified_steps == 6 and runtime.navigation_count == 3
        head = fixture[0].get(grant.id)
        assert head.revision == 4 and len(head.continuations) == 3
        assert (head.context, head.request, head.issued_at) == (
            grant.context,
            grant.request,
            grant.issued_at,
        )
        assert (
            head.effective_context.current_url_fingerprint != head.context.current_url_fingerprint
        )
        assert [r.authorization_revision for r in fixture[0].list_steps(grant.id)] == [
            1,
            1,
            2,
            2,
            3,
            3,
        ]
        assert fixture[0].require_current(head.id, head.revision, utc_now()) == head
        assert (
            ApplicationCoordinator(fixture[0], driver).run(grant.id, 1).reason
            == "AUTHORITY_CHANGED"
        )
        assert runtime.navigation_count == 3
        assert not report.submitted
    finally:
        db.close()


@pytest.mark.parametrize(
    "change", ["operation", "source", "account", "url", "profile", "session", "page", "missing"]
)
def test_unprovable_continuation_holds_without_repeating_next(
    fixture: FixtureData, change: str
) -> None:
    driver, grant, runtime, _service, db = native(fixture)

    def mutate(after: Any, scope: Any) -> tuple[Any, Any]:
        if scope.authority.control_key != "next":
            return after, scope
        if change in {"operation", "source"}:
            scope = scope.model_copy(
                update={
                    "authority": scope.authority.model_copy(
                        update={
                            "operation_id"
                            if change == "operation"
                            else "source_authority_fingerprint": str(uuid4())
                            if change == "operation"
                            else "0" * 64,
                        }
                    )
                }
            )
        elif change == "account":
            after = after.model_copy(
                update={
                    "authority_context": after.authority_context.model_copy(
                        update={"account_context_fingerprint": "0" * 64}
                    )
                }
            )
        elif change != "missing":
            field_name = {
                "url": "current_url_fingerprint",
                "profile": "profile_name",
                "session": "session_id",
                "page": "page_fingerprint",
            }[change]
            scope = scope.model_copy(update={field_name: "0" * (64 if change == "url" else 32)})
        return after, scope

    runtime.mutate = mutate
    if change == "missing":
        runtime.consume_confirmed_operation.side_effect = ValueError("Lost native proof")
    try:
        report = ApplicationCoordinator(fixture[0], driver).run(grant.id, 1)
        assert report.reason == "NAVIGATION_CONTINUATION_UNPROVEN", report
        assert report.verified_steps == 2 and runtime.navigation_count == 1
        assert fixture[0].get(grant.id) == grant
        again = ApplicationCoordinator(fixture[0], driver).run(grant.id, 1)
        assert again.status == "BLOCKED" and runtime.navigation_count == 1
        assert fixture[0].list_steps(grant.id)[-1].state == "VERIFIED"
    finally:
        db.close()


def test_revocation_and_old_receipt_reading_follow_derived_revision(fixture: FixtureData) -> None:
    driver, grant, _, _, db = native(fixture)
    try:
        ApplicationCoordinator(fixture[0], driver).run(grant.id, 1)
        head = fixture[0].get(grant.id)
        retired = fixture[0].retire(head.id, head.revision, "REVOKED", utc_now())
        assert retired.context == grant.context and retired.continuations == head.continuations
        assert len(fixture[0].list_steps(grant.id)) == 6
        with pytest.raises(ApplicationAuthorizationConflictError):
            fixture[0].require_current(head.id, head.revision, utc_now())
    finally:
        db.close()


@pytest.mark.parametrize("change", ["request", "reordered", "duplicate", "binding", "source"])
def test_continuation_shape_cannot_expand_native_authority(
    fixture: FixtureData, change: str
) -> None:
    driver, grant, _, _, db = native(fixture)
    try:
        ApplicationCoordinator(fixture[0], driver).run(grant.id, 1)
        head = fixture[0].get(grant.id)
        payload = head.model_dump()
        links = list(payload["continuations"])
        if change == "request":
            payload["request"]["max_navigation_steps"] = 1
        elif change == "reordered":
            links.reverse()
        elif change == "duplicate":
            links[1]["browser_action_id"] = links[0]["browser_action_id"]
        elif change == "binding":
            links[0]["destination_binding_revision"] = 2
        else:
            links[0]["from_context_fingerprint"] = "0" * 64
        payload["continuations"] = links
        with pytest.raises(ValidationError):
            ApplicationAuthorization.model_validate(payload)
    finally:
        db.close()


def test_missing_same_url_continuation_cannot_resume_old_grant(fixture: FixtureData) -> None:
    driver, grant, runtime, _service, db = native(fixture)

    def same_url(after: Any, scope: Any) -> tuple[Any, Any]:
        return after.model_copy(
            update={
                "authority_context": after.authority_context.model_copy(
                    update={"current_url_fingerprint": grant.context.current_url_fingerprint}
                )
            }
        ), scope

    runtime.mutate = same_url
    runtime.consume_confirmed_operation.side_effect = ValueError("Missing exact proof")
    try:
        report = ApplicationCoordinator(fixture[0], driver).run(grant.id, 1)
        assert report.reason == "NAVIGATION_CONTINUATION_UNPROVEN"
        assert runtime.navigation_count == 1
        again = ApplicationCoordinator(fixture[0], driver).run(grant.id, 1)
        assert again.status == "BLOCKED" and runtime.effects == 2
    finally:
        db.close()


@pytest.mark.parametrize("change", ["operation_id", "control_key", "source_authority_fingerprint"])
def test_employer_next_requires_exact_application_receipt(session: Any, change: str) -> None:
    from job_apply_pro.services.employer_handoff import EmployerReviewError
    from test_employer_handoff_service import continuation_fixture

    employer, repo, before, browser, result = continuation_fixture(session)
    expected = browser.consume_confirmed_operation.return_value.authority.model_copy(
        update={
            change: str(uuid4()) if change == "operation_id" else "0" * 64,
        }
    )
    with pytest.raises(EmployerReviewError):
        employer.continue_after_native_navigation(before, result, expected_authority=expected)
    browser.consume_confirmed_operation.assert_called_once_with(result)
    assert repo.binding(before.id) == before


def test_employer_next_consumes_exact_runtime_proof_only_once(session: Any) -> None:
    from test_employer_handoff_service import continuation_fixture

    employer, repo, before, browser, result = continuation_fixture(session)
    expected = browser.consume_confirmed_operation.return_value.authority
    updated = employer.continue_after_native_navigation(before, result, expected_authority=expected)
    browser.consume_confirmed_operation.assert_called_once_with(result)
    assert updated.continuation.browser_action_id == result.id
    assert repo.binding(before.id) == updated


def test_actual_refresh_retains_exact_saved_board_identity(
    fixture: FixtureData, session: Any, tmp_path: Any
) -> None:
    from unittest.mock import Mock

    from job_apply_pro.domain.job_discovery import LinkedInSavedJobReview
    from job_apply_pro.domain.portals import PortalKind
    from job_apply_pro.storage.models import JobDiscoverySnapshotRow
    from test_application_authority_service import setup as ready_setup
    from test_application_authorization import request

    with fixture[2]() as source_session:
        source_row = source_session.get(JobDiscoverySnapshotRow, fixture[1].job_id)
        assert source_row is not None
        source = LinkedInSavedJobReview.model_validate(source_row.review_json)
    service, ready_fixture, command, browser, supervised = ready_setup(session, tmp_path)
    ready = service.readiness.snapshot(ready_fixture.application_id)
    service.readiness = Mock(
        snapshot=Mock(return_value=ready.model_copy(update={"source": source}))
    )
    run = supervised.get.return_value.model_copy(
        update={"portal": PortalKind.LINKEDIN, "allowed_origins": ["https://www.linkedin.com"]}
    )
    supervised.get.return_value = run
    record = browser.observe.return_value
    observed = record.observation.model_copy(
        update={
            "url": source.source_url,
            "origin": "https://www.linkedin.com",
            "page_type": "APPLICATION_FORM",
        }
    )
    browser.observe.return_value = record.model_copy(
        update={"observation": observed, "allowed_origins": run.allowed_origins}
    )
    context = service.preview(ready_fixture.application_id, command)
    now = utc_now()
    grant = ApplicationAuthorization(
        id="synthetic-board-authority",
        revision=1,
        status="ACTIVE",
        context=context,
        request=request(context),
        issued_at=now,
        updated_at=now,
    )
    changed = observed.model_copy(update={"url": source.source_url + "?step=2"})
    assert (
        service.refresh(
            grant, observed=browser.observe.return_value.model_copy(update={"observation": changed})
        )
        == context
    )
    for bad_url in (
        "https://www.linkedin.com/jobs/view/999999999/",
        "https://www.linkedin.com/apply",
    ):
        with pytest.raises(ValueError):
            service.refresh(
                grant,
                observed=browser.observe.return_value.model_copy(
                    update={"observation": changed.model_copy(update={"url": bad_url})}
                ),
            )
