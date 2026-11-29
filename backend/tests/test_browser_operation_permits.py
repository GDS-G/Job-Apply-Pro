from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import AnyHttpUrl

from job_apply_pro.browser.operation_permits import (
    OperationPermitError,
    RuntimeOperationPermit,
    RuntimeOperationPermits,
    RuntimeOperationScope,
)
from job_apply_pro.browser.worker_process import BrowserWorker
from job_apply_pro.domain.browser import (
    BrowserAuthorityContext,
    BrowserEngine,
    BrowserObservation,
    BrowserSessionSnapshot,
    BrowserSessionState,
)
from test_application_routing import field, observation
from test_browser_runtime import _fill
from test_opaque_target_runtime import begin, server


def fixture() -> tuple[BrowserSessionSnapshot, Any, Any]:
    observed = observation(controls=[field()]).model_copy(
        update={
            "authority_context": BrowserAuthorityContext(
                browser_context_id="c" * 43,
                account_context_fingerprint="a" * 64,
                current_url_fingerprint=b"u".hex() * 32,
            )
        }
    )
    action = _fill("First name", "Fixture")
    scope = RuntimeOperationScope(
        operation_id=str(uuid4()),
        application_id="app",
        run_id="run",
        control_key=observed.controls[0].control_key,
        source_authority_fingerprint="a" * 64,
    )
    authority = Mock()
    authority.validate_runtime_operation.return_value = scope
    now = datetime.now(UTC)
    snapshot = BrowserSessionSnapshot(
        id="session",
        workflow_id="workflow",
        engine=BrowserEngine.CHROMIUM,
        profile_name="profile",
        state=BrowserSessionState.ACTIVE,
        current_url=observed.url,
        allowed_origins=[observed.origin],
        observation=observed,
        action_count=0,
        created_at=now,
        updated_at=now,
    )
    return snapshot, action, authority


def test_exact_permit_is_one_use_and_revalidates_persisted_authority() -> None:
    snapshot, action, authority = fixture()
    permits = RuntimeOperationPermits()
    permit = permits.issue(snapshot, action, authority)
    proof = permits.consume(permit, snapshot, action)
    assert (
        proof.authority.operation_id
        == authority.validate_runtime_operation.return_value.operation_id
    )
    assert authority.validate_runtime_operation.call_count == 2
    with pytest.raises(OperationPermitError, match="consumed"):
        permits.consume(permit, snapshot, action)


@pytest.mark.parametrize(
    "change",
    [
        "action",
        "account",
        "url",
        "context",
        "page",
        "profile",
        "origins",
        "source",
        "control",
        "forged",
        "expired",
    ],
)
def test_stale_or_forged_permit_is_consumed_without_dispatch(change: str, monkeypatch: Any) -> None:
    snapshot, action, authority = fixture()
    permits = RuntimeOperationPermits()
    permit = permits.issue(snapshot, action, authority)
    observed = snapshot.observation
    assert observed is not None and observed.authority_context is not None
    if change == "action":
        action = action.model_copy(update={"value": "Other"})
    elif change in {"account", "url", "context"}:
        key = {
            "account": "account_context_fingerprint",
            "url": "current_url_fingerprint",
            "context": "browser_context_id",
        }[change]
        observed = observed.model_copy(
            update={
                "authority_context": observed.authority_context.model_copy(
                    update={key: "f" * (43 if change == "context" else 64)}
                )
            }
        )
    elif change == "page":
        observed = observed.model_copy(update={"page_fingerprint": "new"})
    elif change == "control":
        observed = observed.model_copy(
            update={
                "controls": [observed.controls[0].model_copy(update={"legal_attestation": True})]
            }
        )
    elif change in {"profile", "origins"}:
        snapshot = snapshot.model_copy(
            update={
                "profile_name" if change == "profile" else "allowed_origins": "other"
                if change == "profile"
                else ["https://other.example.com"]
            }
        )
    elif change == "source":
        scope = authority.validate_runtime_operation.return_value
        authority.validate_runtime_operation.return_value = scope.model_copy(
            update={"source_authority_fingerprint": "b" * 64}
        )
    elif change == "forged":
        permit = RuntimeOperationPermit(permit.token)
    elif change == "expired":
        monkeypatch.setattr("job_apply_pro.browser.operation_permits.time.time", lambda: 1e20)
    snapshot = snapshot.model_copy(update={"observation": observed})
    with pytest.raises(OperationPermitError):
        permits.consume(permit, snapshot, action)
    with pytest.raises(OperationPermitError, match="consumed"):
        permits.consume(permit, snapshot, action)


def test_legacy_observation_cannot_authorize_a_permit() -> None:
    snapshot, action, authority = fixture()
    assert snapshot.observation is not None
    old = snapshot.observation.model_copy(update={"authority_context": None})
    with pytest.raises(OperationPermitError):
        RuntimeOperationPermits().issue(
            snapshot.model_copy(update={"observation": old}), action, authority
        )


def test_worker_rechecks_context_and_rejects_duplicate_permitted_effect(tmp_path: Path) -> None:
    worker = BrowserWorker()
    try:
        with server({"body": "<h1>Application</h1><label>First name<input></label>"}) as origin:
            seen = begin(worker, tmp_path, origin)
            snapshot, action, authority = fixture()
            snapshot = snapshot.model_copy(
                update={
                    "id": "source",
                    "profile_name": "source-profile",
                    "observation": seen,
                    "current_url": seen.url,
                    "allowed_origins": [origin],
                }
            )
            authority.validate_runtime_operation.return_value = (
                authority.validate_runtime_operation.return_value.model_copy(
                    update={"control_key": seen.controls[0].control_key}
                )
            )
            permits = RuntimeOperationPermits()
            permit = permits.issue(snapshot, action, authority)
            proof = permits.consume(permit, snapshot, action)
            result = worker.execute_permitted(
                "source", action.model_dump(mode="json"), proof.model_dump(mode="json")
            )
            assert result["verified"] is True
            duplicate = worker.execute_permitted(
                "source", action.model_dump(mode="json"), proof.model_dump(mode="json")
            )
            assert duplicate["disposition"] == "NOT_APPLIED"
            seen = BrowserObservation.model_validate(worker.observe("source"))
            snapshot = snapshot.model_copy(update={"observation": seen})
            next_action = _fill("First name", "Other")
            permit = permits.issue(snapshot, next_action, authority)
            proof = permits.consume(permit, snapshot, next_action)
            worker._sessions["source"].active_page.evaluate(
                "() => localStorage.setItem('account', 'changed')"
            )
            result = worker.execute_permitted(
                "source", next_action.model_dump(mode="json"), proof.model_dump(mode="json")
            )
            assert result["disposition"] == "NOT_APPLIED"
            assert (
                worker._sessions["source"]
                .active_page.get_by_label("First name", exact=True)
                .input_value()
                == "Fixture"
            )
    finally:
        worker.close()


def test_authority_url_fingerprint_changes_with_private_query_without_raw_leak(
    tmp_path: Path,
) -> None:
    worker = BrowserWorker()
    try:
        with server({"body": "<h1>Application</h1>"}) as origin:
            seen = begin(worker, tmp_path, origin)
            assert seen.authority_context is not None
            worker._sessions["source"].active_page.evaluate(
                "() => history.replaceState({}, '', '?job=42')"
            )
            after = BrowserObservation.model_validate(worker.observe("source"))
            assert after.authority_context is not None
            assert (
                after.authority_context.current_url_fingerprint
                != seen.authority_context.current_url_fingerprint
            )
            assert "job=42" not in after.authority_context.model_dump_json()
    finally:
        worker.close()


def test_runtime_uses_durable_operation_identity_across_fresh_permits_and_instances(
    session: Any,
    tmp_path: Path,
) -> None:
    from job_apply_pro.browser.client import BrowserWorkerClient
    from job_apply_pro.domain.browser import BrowserSessionCreate
    from job_apply_pro.services.browser_runtime import BrowserSessionStateError
    from test_browser_runtime import _create_workflow, _service

    worker = BrowserWorkerClient(timeout_seconds=75)
    try:
        workflow = _create_workflow(session)
        with server({"body": "<h1>Application</h1><label>First name<input></label>"}) as origin:
            runtime = _service(session, tmp_path, worker)
            # This test fixture explicitly replaces persisted application authority;
            # loopback itself grants no production authority or binding bypass.
            repository = Mock()
            repository.is_private_session.return_value = False
            runtime._employer_handoffs = repository
            started = runtime.create_session(
                BrowserSessionCreate(
                    workflow_id=workflow,
                    start_url=AnyHttpUrl(origin),
                    profile_name="fixture-operation",
                )
            )
            assert started.observation is not None
            _, action, authority = fixture()
            authority.validate_runtime_operation.return_value = (
                authority.validate_runtime_operation.return_value.model_copy(
                    update={"control_key": started.observation.controls[0].control_key}
                )
            )
            permit = runtime.prepare_operation(started.id, action, authority)
            result = runtime.execute_permitted_action(started.id, action, permit)
            assert result.verified and result.error is None
            assert len(runtime.list_actions(started.id)) == 1
            receipt = runtime.consume_confirmed_operation(result)
            assert receipt.authority == authority.validate_runtime_operation.return_value
            from job_apply_pro.services.browser_runtime import BrowserPolicyError

            with pytest.raises(BrowserPolicyError, match="unavailable"):
                runtime.consume_confirmed_operation(result)
            fresh = _service(session, tmp_path, worker)
            fresh._employer_handoffs = repository
            permit = fresh.prepare_operation(started.id, action, authority)
            with pytest.raises(BrowserSessionStateError, match="consumed"):
                fresh.execute_permitted_action(started.id, action, permit)
            assert len(fresh.list_actions(started.id)) == 1
            repository.require_operation_context.assert_called()
            runtime.stop(started.id)
    finally:
        worker.close()


def test_private_worker_still_denies_legacy_path_but_accepts_exact_bound_permit(
    tmp_path: Path,
) -> None:
    from test_opaque_target_runtime import admission

    worker = BrowserWorker()
    try:
        target_state: dict[str, Any] = {
            "body": "<h1>Application</h1><label>First name<input></label>"
        }
        source_state: dict[str, Any] = {}
        with server(target_state) as target, server(source_state) as source:
            source_state["body"] = f'<a href="{target}/apply?job=42">Apply</a>'
            seen = begin(worker, tmp_path, source)
            observed = BrowserObservation.model_validate(
                worker.start_target_session(admission(seen, tmp_path))
            )
            snapshot, action, authority = fixture()
            snapshot = snapshot.model_copy(
                update={
                    "id": "target",
                    "profile_name": "target-profile",
                    "observation": observed,
                    "allowed_origins": [target],
                    "current_url": observed.url,
                }
            )
            scope = authority.validate_runtime_operation.return_value
            authority.validate_runtime_operation.return_value = scope.model_copy(
                update={
                    "control_key": observed.controls[0].control_key,
                    "employer_binding_id": "fixture-binding",
                    "employer_binding_revision": 2,
                }
            )
            with pytest.raises(PermissionError, match="DESTINATION_BINDING_REQUIRED"):
                worker.execute("target", action.model_dump(mode="json"))
            permits = RuntimeOperationPermits()
            permit = permits.issue(snapshot, action, authority)
            proof = permits.consume(permit, snapshot, action)
            result = worker.execute_permitted(
                "target", action.model_dump(mode="json"), proof.model_dump(mode="json")
            )
            assert result["verified"] is True and result["error_code"] is None
            assert "job=42" not in str(result)
    finally:
        worker.close()


def test_runtime_uncertain_permitted_effect_never_automatically_retries(
    session: Any, tmp_path: Path
) -> None:
    from job_apply_pro.browser.client import BrowserWorkerClient
    from job_apply_pro.domain.browser import BrowserSessionCreate
    from job_apply_pro.services.browser_runtime import (
        BrowserActionUncertainError,
        BrowserSessionStateError,
    )
    from test_browser_runtime import _create_workflow, _service

    worker = BrowserWorkerClient(timeout_seconds=75)
    try:
        workflow = _create_workflow(session)
        body = (
            '<h1>Application</h1><label>First name<input oninput="this.value=String(42)"></label>'
        )
        with server({"body": body}) as origin:
            runtime = _service(session, tmp_path, worker)
            repository = Mock()
            repository.is_private_session.return_value = False
            runtime._employer_handoffs = repository
            started = runtime.create_session(
                BrowserSessionCreate(
                    workflow_id=workflow,
                    start_url=AnyHttpUrl(origin),
                    profile_name="fixture-uncertain",
                )
            )
            assert started.observation is not None
            _, action, authority = fixture()
            authority.validate_runtime_operation.return_value = (
                authority.validate_runtime_operation.return_value.model_copy(
                    update={"control_key": started.observation.controls[0].control_key}
                )
            )
            permit = runtime.prepare_operation(started.id, action, authority)
            with pytest.raises(BrowserActionUncertainError):
                runtime.execute_permitted_action(started.id, action, permit)
            with pytest.raises(BrowserSessionStateError):
                runtime.prepare_operation(started.id, action, authority)
            assert len(runtime.list_actions(started.id)) == 1
            assert not runtime.list_actions(started.id)[0].verified
            runtime.stop(started.id)
    finally:
        worker.close()
