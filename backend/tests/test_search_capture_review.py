from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from job_apply_pro.api.routes.browser import get_browser_service
from job_apply_pro.api.routes.search_policy import get_capture_reader, get_repository
from job_apply_pro.config import get_settings
from job_apply_pro.domain.browser import BrowserSessionSnapshot, BrowserStructuredJobPosting
from job_apply_pro.domain.portals import SupervisedPortalRunSnapshot
from job_apply_pro.domain.search_policy import CapturedSearchReviewCommand, SearchPolicyReference
from job_apply_pro.domain.workbench import WorkflowRunSnapshot
from job_apply_pro.main import create_app
from job_apply_pro.services.search_capture_review import SearchCaptureReviewService
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository
from test_board_adapters import observation
from test_search_policy import ORIGIN, PROFILE, binding, policy
from test_search_policy import repository as repository


def context() -> tuple[SupervisedPortalRunSnapshot, BrowserSessionSnapshot, WorkflowRunSnapshot]:
    now = datetime.now(UTC)
    captured = observation(
        policy().portal,
        url=policy().saved_search_url,
        observed_at=now,
        structured_job_postings_complete=True,
        structured_job_postings=[
            BrowserStructuredJobPosting(
                title="Software Engineer",
                employer="Fixture",
                source_url=ORIGIN + "/jobs/view/123",
                description="Python",
            )
        ],
    )
    browser = BrowserSessionSnapshot(
        id=str(UUID(int=4)),
        workflow_id="workflow",
        engine=binding().browser_engine,
        profile_name=binding().browser_profile_name,
        state="USER_TAKEOVER",
        current_url=captured.url,
        allowed_origins=[ORIGIN],
        observation=captured,
        action_count=0,
        created_at=now,
        updated_at=now,
    )
    run = SupervisedPortalRunSnapshot(
        id=str(UUID(int=5)),
        portal=policy().portal,
        workflow_id="workflow",
        browser_session_id=browser.id,
        state="AWAITING_USER",
        current_url=captured.url,
        allowed_origins=[ORIGIN],
        page_fingerprint=captured.page_fingerprint,
        disposition="USER_ACTION_REQUIRED",
        intervention_reasons=["USER_TAKEOVER"],
        evidence=[],
        created_at=now,
        updated_at=now,
    )
    workflow = WorkflowRunSnapshot(
        workflow_id="workflow",
        application_id="application",
        profile_id=str(PROFILE),
        candidate_display_name="Fixture",
        employer="Fixture",
        title="Fixture",
        state="DISCOVERED",
        progress=5,
        updated_at=now,
        events=[],
    )
    return run, browser, workflow


class Reader:
    def __init__(self) -> None:
        self.context = context()
        self.calls = 0
        self.change = False

    def get_capture(
        self, run_id: str, session_id: str
    ) -> tuple[SupervisedPortalRunSnapshot, BrowserSessionSnapshot, WorkflowRunSnapshot]:
        self.calls += 1
        if self.change and self.calls == 2:
            run, browser, workflow = self.context
            return run.model_copy(update={"page_fingerprint": "new"}), browser, workflow
        return self.context


def command() -> CapturedSearchReviewCommand:
    return CapturedSearchReviewCommand(
        reference=SearchPolicyReference(policy_id=policy().id, revision=1),
        run_id=UUID(int=5),
        browser_session_id=UUID(int=4),
        page_fingerprint="sanitized-page-1",
    )


def service(repository: SearchPolicyRepository) -> tuple[SearchCaptureReviewService, Reader]:
    repository.save_binding(binding(), 0)
    repository.save_policy(policy(), 0)
    reader = Reader()
    return SearchCaptureReviewService(repository, reader), reader


def test_cached_results_are_bounded_read_only_and_keep_unknowns(
    repository: SearchPolicyRepository,
) -> None:
    review, reader = service(repository)
    result = review.review(PROFILE, command())
    assert result.mode == "CACHED_CAPTURE_ONLY"
    assert result.navigation_performed is False and result.applications_created == 0
    assert result.pages_observed == 1 and len(result.listings) == 1
    assert result.listings[0].assessment.eligible
    assert result.listings[0].evidence.remote is None
    assert reader.calls == 2


@pytest.mark.parametrize(
    ("position", "changes"),
    [
        (0, {"portal": "INDEED"}),
        (0, {"workflow_id": "another"}),
        (0, {"browser_session_id": "other"}),
        (0, {"current_url": ORIGIN + "/jobs/search?new=1"}),
        (0, {"page_fingerprint": "changed"}),
        (0, {"state": "STOPPED"}),
        (0, {"intervention_reasons": ["CAPTCHA"]}),
        (0, {"allowed_origins": []}),
        (1, {"engine": "chrome"}),
        (1, {"profile_name": "other"}),
        (1, {"state": "ACTIVE"}),
        (1, {"observation": None}),
        (1, {"allowed_origins": []}),
        (1, {"workflow_id": "other"}),
        (1, {"current_url": ORIGIN + "/jobs/search?new=1"}),
        (2, {"profile_id": "other"}),
    ],
)
def test_context_mismatch_is_rejected(
    repository: SearchPolicyRepository, position: int, changes: dict[str, object]
) -> None:
    review, reader = service(repository)
    values = list(reader.context)
    values[position] = values[position].model_copy(update=changes)
    reader.context = tuple(values)  # type: ignore[assignment]
    with pytest.raises((ValueError, RuntimeError)):
        review.review(PROFILE, command())


def test_capture_change_and_staleness_are_rejected(repository: SearchPolicyRepository) -> None:
    review, reader = service(repository)
    reader.change = True
    with pytest.raises((ValueError, RuntimeError), match="changed during"):
        review.review(PROFILE, command())
    reader.change = False
    with pytest.raises((ValueError, RuntimeError), match="stale"):
        review.review(PROFILE, command(), now=datetime.now(UTC) + timedelta(minutes=6))


def test_revision_pin_is_required(repository: SearchPolicyRepository) -> None:
    review, reader = service(repository)
    repository.save_policy(policy(), 1)
    with pytest.raises((ValueError, RuntimeError), match="Pinned"):
        review.review(PROFILE, command())
    assert reader.calls == 0


def test_authenticated_endpoint_has_no_browser_dependency(
    repository: SearchPolicyRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, reader = service(repository)
    monkeypatch.setenv("JAP_API_TOKEN", "synthetic-token")
    get_settings.cache_clear()
    app = create_app()
    app.dependency_overrides[get_repository] = lambda: repository
    app.dependency_overrides[get_capture_reader] = lambda: reader

    def no_browser() -> None:
        raise AssertionError("Read-only review must not request browser runtime")

    app.dependency_overrides[get_browser_service] = no_browser
    client = TestClient(app, headers={"X-Job-Apply-Pro-Token": "synthetic-token"})
    url = f"/api/v1/search/profiles/{PROFILE}/captured-results"
    assert (
        client.post(
            url, json=command().model_dump(mode="json"), headers={"X-Job-Apply-Pro-Token": "wrong"}
        ).status_code
        == 401
    )
    response = client.post(url, json=command().model_dump(mode="json"))
    assert response.status_code == 200, response.text
    assert response.json()["navigation_performed"] is False
    assert (
        client.post(url, json={**command().model_dump(mode="json"), "navigate": True}).status_code
        == 422
    )
    get_settings.cache_clear()


def test_cached_review_truncates_without_fetching_next_page(
    repository: SearchPolicyRepository,
) -> None:
    review, reader = service(repository)
    stored = repository.save_policy(policy().model_copy(update={"max_results": 1}), 1)
    run, browser, workflow = reader.context
    assert browser.observation is not None
    observation = browser.observation.model_copy(
        update={
            "structured_job_postings": [
                *browser.observation.structured_job_postings,
                BrowserStructuredJobPosting(
                    title="Engineer two",
                    employer="Fixture",
                    description="Python",
                    source_url=ORIGIN + "/jobs/view/124",
                ),
            ]
        }
    )
    reader.context = run, browser.model_copy(update={"observation": observation}), workflow
    current = command().model_copy(
        update={
            "reference": SearchPolicyReference(policy_id=stored.policy.id, revision=stored.revision)
        }
    )
    result = review.review(PROFILE, current)
    assert len(result.listings) == 1 and result.truncated
    assert result.pages_observed == 1 and reader.calls == 2
