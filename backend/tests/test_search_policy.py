from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from job_apply_pro.api.routes.browser import get_browser_service
from job_apply_pro.api.routes.search_policy import get_repository
from job_apply_pro.config import get_settings
from job_apply_pro.domain.browser import BrowserEngine, BrowserProfileSnapshot, BrowserProfileState
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.domain.search_policy import (
    ProviderAccountBinding,
    SearchFilters,
    SearchListingEvidence,
    SearchPolicy,
    SearchPolicyReference,
)
from job_apply_pro.main import create_app
from job_apply_pro.services.search_discovery import (
    ObservedSearchPage,
    SearchDiscoveryCoordinator,
    validate_browser_binding,
)
from job_apply_pro.services.search_filtering import assess_filters
from job_apply_pro.storage.database import Base
from job_apply_pro.storage.models import CandidateProfileRow
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository

PROFILE = UUID(int=1)
ORIGIN = "https://www.linkedin.com"


def binding() -> ProviderAccountBinding:
    return ProviderAccountBinding(
        id=UUID(int=2),
        profile_id=PROFILE,
        portal=PortalKind.LINKEDIN,
        browser_engine=BrowserEngine.CHROMIUM,
        browser_profile_name="existing",
        allowed_origins=(ORIGIN,),
        enabled=True,
    )


def policy() -> SearchPolicy:
    return SearchPolicy(
        id=UUID(int=3),
        profile_id=PROFILE,
        account_binding_id=UUID(int=2),
        account_binding_revision=1,
        portal=PortalKind.LINKEDIN,
        enabled=True,
        saved_search_url=ORIGIN + "/jobs/search",
        filters=SearchFilters(titles=("Engineer",)),
    )


def browser_profile() -> BrowserProfileSnapshot:
    return BrowserProfileSnapshot(
        engine=BrowserEngine.CHROMIUM,
        profile_name="existing",
        state=BrowserProfileState.AVAILABLE,
        allowed_origins=[ORIGIN],
        session_count=1,
        last_used_at=datetime.now(UTC),
    )


def listing(**changes: object) -> SearchListingEvidence:
    data: dict[str, object] = dict(
        portal="LINKEDIN",
        canonical_url=ORIGIN + "/jobs/view/1",
        page_fingerprint="observed",
        title="Software Engineer",
        employer="Observed employer",
        location=None,
        remote=None,
        description="Python SQL",
    )
    data.update(changes)
    return SearchListingEvidence.model_validate(data)


@pytest.fixture
def repository(tmp_path: Path) -> SearchPolicyRepository:
    engine = create_engine(f"sqlite:///{tmp_path / 'search.sqlite'}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(
            CandidateProfileRow(
                id=str(PROFILE),
                display_name="Synthetic",
                encrypted_contact="fixture",
                status="ACTIVE",
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
        )
        session.commit()
    return SearchPolicyRepository(sessionmaker(bind=engine))


def test_revision_pins_and_origin_scope(repository: SearchPolicyRepository) -> None:
    repository.save_binding(binding(), 0)
    repository.save_policy(policy(), 0)
    reference = SearchPolicyReference(policy_id=policy().id, revision=1)
    assert repository.resolve(PROFILE, reference)[0].revision == 1
    with pytest.raises(RecurringWorkflowConflictError):
        repository.save_policy(policy(), 0)
    with pytest.raises(ValueError):
        repository.save_policy(
            policy().model_copy(update={"saved_search_url": "https://evil.test/jobs"}), 1
        )
    repository.save_binding(binding(), 1)
    with pytest.raises(RecurringWorkflowConflictError):
        repository.resolve(PROFILE, reference)
    assert not repository.configuration(PROFILE).execution_available


@pytest.mark.parametrize(
    "filters",
    [
        SearchFilters(remote=True),
        SearchFilters(locations=("New York",)),
        SearchFilters(minimum_compensation=1),
        SearchFilters(maximum_posting_age_days=30),
        SearchFilters(maximum_travel_percent=0),
        SearchFilters(clearance="none"),
        SearchFilters(sponsorship=False),
        SearchFilters(industry="Technology"),
        SearchFilters(seniority="Senior"),
    ],
)
def test_unknown_never_matches(filters: SearchFilters) -> None:
    result = assess_filters(filters, listing())
    assert result.outcome == "UNKNOWN"
    assert not result.eligible


def test_filter_semantics() -> None:
    assert assess_filters(
        SearchFilters(titles=("Engineer",), required_keywords=("Python",)), listing()
    ).eligible
    assert (
        assess_filters(SearchFilters(excluded_keywords=("SQL",)), listing()).outcome == "NO_MATCH"
    )
    assert assess_filters(SearchFilters(remote=False), listing(remote=False)).eligible
    assert (
        assess_filters(
            SearchFilters(required_keywords=("Python",)), listing(description=None)
        ).outcome
        == "UNKNOWN"
    )


@pytest.mark.parametrize(
    "origin",
    [
        "https://*.linkedin.com",
        "https://user@linkedin.com",
        "http://linkedin.com",
        "https://linkedin.com/path",
        "https://linkedin.com/",
    ],
)
def test_invalid_origins(origin: str) -> None:
    with pytest.raises(ValueError):
        ProviderAccountBinding.model_validate(
            {**binding().model_dump(), "allowed_origins": [origin]}
        )


def test_lifecycle_revalidation() -> None:
    for state in (
        BrowserProfileState.RETIRED,
        BrowserProfileState.ACTIVE,
        BrowserProfileState.CLEANUP_PENDING,
    ):
        with pytest.raises(RecurringWorkflowConflictError):
            validate_browser_binding(
                binding(), [browser_profile().model_copy(update={"state": state})]
            )


class Observer:
    def __init__(self, pages: list[ObservedSearchPage]):
        self.pages = pages
        self.calls = 0

    def observe(
        self,
        policy: SearchPolicy,
        binding: ProviderAccountBinding,
        url: str,
        remaining_results: int,
    ) -> ObservedSearchPage:
        page = self.pages[self.calls]
        self.calls += 1
        return page


def test_bounded_discovery_deduplicates_and_filters(repository: SearchPolicyRepository) -> None:
    repository.save_binding(binding(), 0)
    repository.save_policy(policy().model_copy(update={"max_results": 1}), 0)
    observer = Observer(
        [
            ObservedSearchPage(
                source_url=str(policy().saved_search_url),
                page_fingerprint="observed",
                listings=[listing(), listing(), listing(canonical_url=ORIGIN + "/jobs/view/2")],
            )
        ]
    )
    result = SearchDiscoveryCoordinator(repository, lambda: [browser_profile()], observer).discover(
        PROFILE, SearchPolicyReference(policy_id=policy().id, revision=1)
    )
    assert len(result.listings) == 1 and result.listings[0].assessment.eligible
    assert result.truncated and observer.calls == 1


def test_pagination_escape_is_blocked(repository: SearchPolicyRepository) -> None:
    repository.save_binding(binding(), 0)
    repository.save_policy(policy().model_copy(update={"max_pages": 2}), 0)
    observer = Observer(
        [
            ObservedSearchPage(
                source_url=str(policy().saved_search_url),
                page_fingerprint="observed",
                listings=[],
                next_url="https://evil.test/jobs",
            )
        ]
    )
    with pytest.raises(RecurringWorkflowConflictError):
        SearchDiscoveryCoordinator(repository, lambda: [browser_profile()], observer).discover(
            PROFILE, SearchPolicyReference(policy_id=policy().id, revision=1)
        )
    assert observer.calls == 1


def test_authenticated_api_and_profile_validation(
    repository: SearchPolicyRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JAP_API_TOKEN", "synthetic-token")
    get_settings.cache_clear()
    app = create_app()
    app.dependency_overrides[get_repository] = lambda: repository

    class Browser:
        def list_profiles(self) -> list[BrowserProfileSnapshot]:
            return [browser_profile()]

    app.dependency_overrides[get_browser_service] = Browser
    client = TestClient(app, headers={"X-Job-Apply-Pro-Token": "synthetic-token"})
    url = f"/api/v1/search/profiles/{PROFILE}"
    assert client.get(url, headers={"X-Job-Apply-Pro-Token": "wrong"}).status_code == 401
    assert (
        client.post(
            url + "/binding",
            json={"binding": binding().model_dump(mode="json"), "expected_revision": 0},
        ).status_code
        == 200
    )
    command = {"policy": policy().model_dump(mode="json"), "expected_revision": 0}
    assert client.post(url + "/policy", json=command).status_code == 200
    assert client.post(url + "/policy", json=command).status_code == 409
    assert client.get(url).json()["execution_available"] is False
    assert client.post(url + "/run").status_code == 404
    get_settings.cache_clear()


def test_observed_structured_search_preserves_unknown_remote() -> None:
    from job_apply_pro.domain.browser import BrowserStructuredJobPosting
    from job_apply_pro.services.search_observation import observe_search_page
    from test_board_adapters import observation

    captured = observation(
        PortalKind.LINKEDIN,
        url=ORIGIN + "/jobs/search/",
        structured_job_postings_complete=True,
        structured_job_postings=[
            BrowserStructuredJobPosting(
                title="Remote Engineer",
                employer="Observed",
                description="Python",
                location="Remote",
                source_url=ORIGIN + "/jobs/view/123",
            )
        ],
    )
    result = observe_search_page(captured, binding(), now=captured.observed_at)
    assert len(result.listings) == 1
    assert result.listings[0].remote is None
    assert result.listings[0].location == "Remote"
    assert result.next_url is None


def test_incomplete_or_stale_structured_search_blocks() -> None:
    from datetime import timedelta

    from job_apply_pro.portals.board_adapters import BoardAdapterError
    from job_apply_pro.services.search_observation import observe_search_page
    from test_board_adapters import observation

    captured = observation(PortalKind.LINKEDIN, url=ORIGIN + "/jobs/search/")
    with pytest.raises(BoardAdapterError):
        observe_search_page(captured, binding(), now=captured.observed_at)
    with pytest.raises(BoardAdapterError):
        observe_search_page(
            captured.model_copy(update={"structured_job_postings_complete": True}),
            binding(),
            now=captured.observed_at + timedelta(minutes=6),
        )


def test_search_migration_schema_matches_models(tmp_path: Path) -> None:
    import importlib.util

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import inspect

    path = Path(__file__).parents[1] / "migrations/versions/20261105_0034_search_policy.py"
    spec = importlib.util.spec_from_file_location("search_migration", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(f"sqlite:///{tmp_path / 'migration.sqlite'}")
    with engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            module.upgrade()
        inspector = inspect(connection)
        assert set(inspector.get_table_names()) == {
            "provider_account_bindings",
            "candidate_search_policies",
        }
        assert {
            tuple(fk["constrained_columns"])
            for fk in inspector.get_foreign_keys("candidate_search_policies")
        } == {("profile_id",), ("account_binding_id",)}
        with Operations.context(MigrationContext.configure(connection)):
            module.downgrade()
        assert inspect(connection).get_table_names() == []


def test_schedule_references_are_scoped_and_pinned(repository: SearchPolicyRepository) -> None:
    from job_apply_pro.domain.recurring_workflows import DailyWorkflowSchedule

    reference = SearchPolicyReference(policy_id=policy().id, revision=1)
    schedule = DailyWorkflowSchedule(
        id=UUID(int=9), profile_id=PROFILE, time_zone="UTC", hour=8, search_policies=(reference,)
    )
    with pytest.raises(RecurringWorkflowConflictError):
        repository.save_schedule(schedule, expected_revision=0)
    repository.save_binding(binding(), 0)
    repository.save_policy(policy(), 0)
    assert repository.save_schedule(schedule, expected_revision=0).policy.search_policies == (
        reference,
    )
    repository.save_policy(policy(), 1)
    with pytest.raises(RecurringWorkflowConflictError):
        repository.save_schedule(schedule, expected_revision=1)
