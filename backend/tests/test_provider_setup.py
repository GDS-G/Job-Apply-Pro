from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest

from job_apply_pro.browser.worker_process import BrowserWorker, WorkerSession
from job_apply_pro.domain.browser import BrowserSessionCreate, BrowserSessionSnapshot
from job_apply_pro.domain.provider_setup import (
    ProviderSetupApproval,
    ProviderSetupCommand,
    ProviderSetupReview,
    ProviderSetupScope,
)
from job_apply_pro.services.browser_runtime import BrowserPolicyError, BrowserRuntimeService
from job_apply_pro.services.provider_setup import (
    ProviderSetupService,
    invalidate_provider_setup_reviews,
)
from job_apply_pro.storage.provider_setup_repository import ProviderSetupRepository
from job_apply_pro.storage.repositories import BrowserRuntimeRepository
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository
from test_search_policy import PROFILE
from test_search_policy import repository as repository


def setup(
    repository: SearchPolicyRepository, tmp_path: Path, *, enabled: bool = True
) -> tuple[ProviderSetupService, BrowserRuntimeService, Mock, Mock]:
    session = repository._session_factory()
    stored = BrowserRuntimeRepository(session)
    worker, guard, workbench, checkpoints = Mock(), Mock(), Mock(), Mock()
    guard.is_private_session.return_value = False
    workbench.get_snapshot.side_effect = AssertionError("No fake application may be required")

    def call(method: str, params: dict[str, object]) -> dict[str, object]:
        if method == "start_provider_setup":
            scope = ProviderSetupScope.model_validate(params["provider_scope"])
            assert params["workflow_id"] == scope.workflow_id
            assert params["headless"] is False
            fake = SimpleNamespace(observation_sequence=0, start_url=scope.start_url)
            return (
                BrowserWorker()
                ._provider_observation(cast(WorkerSession, fake))
                .model_dump(mode="json")
            )
        if method == "stop_provider_setup":
            return {"trace_path": None}
        raise AssertionError(method)

    worker.call.side_effect = call
    runtime = BrowserRuntimeService(
        stored,
        workbench,
        checkpoints,
        Mock(),
        worker,
        Mock(),
        browser_data_dir=tmp_path / "profiles",
        browser_artifact_dir=tmp_path / "artifacts",
        default_headless=False,
        automation_enabled=enabled,
        employer_handoffs=guard,
    )
    service = ProviderSetupService(ProviderSetupRepository(repository._session_factory), runtime)
    invalidate_provider_setup_reviews()
    return service, runtime, worker, checkpoints


def approve(
    service: ProviderSetupService, review: ProviderSetupReview, profile: UUID = PROFILE
) -> BrowserSessionSnapshot:
    return service.open(
        profile,
        review.id,
        ProviderSetupApproval(
            expected_review_fingerprint=review.review_fingerprint,
            confirmation_phrase="OPEN MANUAL PROVIDER SIGN IN",
        ),
    )


def test_manual_setup_creates_profile_without_application_and_closes_available(
    repository: SearchPolicyRepository, tmp_path: Path
) -> None:
    service, runtime, _worker, checkpoints = setup(repository, tmp_path)
    review = service.preview(PROFILE, ProviderSetupCommand(provider="linkedin"))
    assert not runtime.list_profiles()
    opened = approve(service, review)
    assert opened.state == "USER_TAKEOVER"
    assert opened.observation is not None
    assert opened.observation.controls == []
    assert opened.observation.screenshot_path == ""
    assert opened.observation.authority_context is None
    checkpoints.add.assert_not_called()
    with pytest.raises(ValueError):
        approve(service, review)
    with pytest.raises(BrowserPolicyError):
        runtime.restart(opened.id)
    with pytest.raises(BrowserPolicyError):
        runtime.resume(opened.id)
    closed = service.close(PROFILE, review.scope.browser_session_id)
    assert closed.state == "STOPPED"
    assert runtime.list_profiles()[0].state == "AVAILABLE"
    reopened = approve(service, service.preview(PROFILE, ProviderSetupCommand(provider="linkedin")))
    assert reopened.profile_name == opened.profile_name


def test_runtime_switch_and_generic_admission_remain_closed(
    repository: SearchPolicyRepository, tmp_path: Path
) -> None:
    service, runtime, worker, _ = setup(repository, tmp_path, enabled=False)
    review = service.preview(PROFILE, ProviderSetupCommand(provider="linkedin"))
    with pytest.raises(BrowserPolicyError, match="disabled"):
        approve(service, review)
    worker.call.assert_not_called()
    with pytest.raises(BrowserPolicyError):
        runtime.create_session(
            BrowserSessionCreate(
                workflow_id=review.scope.workflow_id,
                start_url=review.start_url,
                profile_name=review.profile_name,
            )
        )
    with pytest.raises(ValueError):
        runtime.create_provider_setup(review.scope, service)


def test_candidate_scope_expiry_invalidation_and_uncertain_no_retry(
    repository: SearchPolicyRepository, tmp_path: Path
) -> None:
    service, _runtime, worker, _ = setup(repository, tmp_path)
    review = service.preview(PROFILE, ProviderSetupCommand(provider="linkedin"))
    with pytest.raises(ValueError):
        approve(service, review, uuid4())
    review = service.preview(PROFILE, ProviderSetupCommand(provider="linkedin"))
    invalidate_provider_setup_reviews()
    with pytest.raises(ValueError):
        approve(service, review)
    review = service.preview(PROFILE, ProviderSetupCommand(provider="linkedin"))
    worker.call.side_effect = RuntimeError("lost response")
    with pytest.raises(RuntimeError):
        approve(service, review)
    with pytest.raises(BrowserPolicyError, match="explicit close"):
        approve(service, service.preview(PROFILE, ProviderSetupCommand(provider="linkedin")))
    assert worker.call.call_count == 1


def test_worker_scope_and_static_receipt_never_read_page(monkeypatch: pytest.MonkeyPatch) -> None:
    worker = BrowserWorker()
    scope = ProviderSetupScope(profile_id=uuid4(), provider="linkedin", browser_session_id=uuid4())
    data = dict(
        session_id=str(scope.browser_session_id),
        workflow_id=scope.workflow_id,
        engine="chromium",
        profile_dir=scope.profile_name,
        allowed_origins=scope.allowed_origins,
        start_url=scope.start_url,
        current_url=scope.start_url,
        headless=False,
        provider_scope=scope.model_dump(),
    )
    monkeypatch.setattr(worker, "_start_session", Mock(return_value={}))
    worker.start_provider_setup(data)
    for key, value in [
        ("headless", True),
        ("current_url", "https://evil.test/"),
        ("profile_dir", "other"),
        ("workflow_id", "job"),
        ("engine", "chrome"),
    ]:
        with pytest.raises(PermissionError):
            worker.start_provider_setup({**data, key: value})
    with pytest.raises(PermissionError):
        worker.start_session(data)
    fake = SimpleNamespace(
        workflow_id=scope.workflow_id, observation_sequence=0, start_url=scope.start_url
    )
    result = worker._observe(cast(WorkerSession, fake))
    assert result.visible_text == result.screenshot_path == ""
    assert result.url == scope.start_url
    assert result.observed_at <= datetime.now(UTC)
    with pytest.raises(PermissionError):
        worker._restart_session(cast(WorkerSession, fake))
    with pytest.raises(PermissionError):
        worker._execute(cast(WorkerSession, fake), Mock())


@pytest.mark.parametrize(
    "url,method,kind,navigation,allowed",
    [
        ("https://www.linkedin.com/checkpoint/", "POST", "document", True, True),
        ("https://evil.test/login", "POST", "document", True, False),
        ("https://evil.test/", "GET", "document", True, False),
        ("https://static.example/style.css", "GET", "stylesheet", False, True),
        ("https://evil.test/account", "GET", "xhr", False, False),
    ],
)
def test_manual_route_blocks_cross_origin_auth_but_allows_public_assets(
    url: str, method: str, kind: str, navigation: bool, allowed: bool
) -> None:
    worker, route = BrowserWorker(), Mock()
    session = SimpleNamespace(allowed_origins={"https://www.linkedin.com"})
    route.request.url, route.request.method, route.request.resource_type = url, method, kind
    route.request.is_navigation_request.return_value = navigation
    route.fetch.return_value.headers = {}
    worker._provider_route(cast(WorkerSession, session), route)
    assert route.fulfill.called is allowed
    assert route.abort.called is not allowed
    if allowed:
        route.fetch.assert_called_once_with(max_redirects=0, max_retries=0)


def test_manual_auth_redirect_is_blocked_before_recipient_contact() -> None:
    route = Mock()
    route.request.url, route.request.method = "https://www.linkedin.com/login", "POST"
    route.request.is_navigation_request.return_value = True
    route.fetch.return_value.headers = {"location": "https://sso.example/callback?secret=hidden"}
    route.fetch.return_value.status = 302
    BrowserWorker()._provider_route(
        cast(WorkerSession, SimpleNamespace(allowed_origins={"https://www.linkedin.com"})), route
    )
    route.abort.assert_called_once_with("blockedbyclient")
    route.fulfill.assert_not_called()


@pytest.mark.parametrize("status,allowed", [("DRAFT", True), ("ACTIVE", True), ("ARCHIVED", False)])
def test_candidate_status_is_validated_without_activation(
    repository: SearchPolicyRepository, tmp_path: Path, status: str, allowed: bool
) -> None:
    from job_apply_pro.storage.models import CandidateProfileRow

    with repository._session_factory() as session:
        row = session.get(CandidateProfileRow, str(PROFILE))
        assert row is not None
        row.status = status
        session.commit()
    service, _, worker, _ = setup(repository, tmp_path)
    if allowed:
        review = service.preview(PROFILE, ProviderSetupCommand(provider="linkedin"))
        approve(service, review)
    else:
        with pytest.raises(ValueError):
            service.preview(PROFILE, ProviderSetupCommand(provider="linkedin"))
        worker.call.assert_not_called()
    with repository._session_factory() as session:
        row = session.get(CandidateProfileRow, str(PROFILE))
        assert row is not None and row.status == status


def test_archiving_after_review_blocks_launch(
    repository: SearchPolicyRepository, tmp_path: Path
) -> None:
    from job_apply_pro.storage.models import CandidateProfileRow

    service, _, worker, _ = setup(repository, tmp_path)
    review = service.preview(PROFILE, ProviderSetupCommand(provider="linkedin"))
    with repository._session_factory() as session:
        row = session.get(CandidateProfileRow, str(PROFILE))
        assert row is not None
        row.status = "ARCHIVED"
        session.commit()
    with pytest.raises(ValueError):
        approve(service, review)
    worker.call.assert_not_called()


def test_explicit_close_after_failed_launch_releases_profile(
    repository: SearchPolicyRepository, tmp_path: Path
) -> None:
    service, runtime, worker, _ = setup(repository, tmp_path)
    review = service.preview(PROFILE, ProviderSetupCommand(provider="linkedin"))
    original_call = worker.call.side_effect
    worker.call.side_effect = RuntimeError("uncertain")
    with pytest.raises(RuntimeError):
        approve(service, review)
    worker.call.side_effect = original_call
    service.close(PROFILE, review.scope.browser_session_id)
    assert runtime.list_profiles()[0].state == "AVAILABLE"
    approve(service, service.preview(PROFILE, ProviderSetupCommand(provider="linkedin")))


def test_explicit_close_prior_runtime_does_not_launch_a_browser() -> None:
    worker = BrowserWorker()
    scope = ProviderSetupScope(profile_id=PROFILE, provider="linkedin", browser_session_id=uuid4())
    assert worker.stop_provider_setup({"provider_scope": scope.model_dump()}) == {
        "trace_path": None
    }
    assert worker._playwright is None
