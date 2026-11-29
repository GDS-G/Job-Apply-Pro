from datetime import UTC, datetime, timedelta
from typing import Any, Self
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from job_apply_pro.domain.browser import BrowserAuthorityContext
from job_apply_pro.domain.recurring_search import (
    RecurringSearchApproval,
    RecurringSearchCommand,
    RecurringSearchControl,
    RecurringSearchGrant,
    RecurringSearchOccurrence,
    recurring_search_review_fingerprint,
)
from job_apply_pro.services.recurring_search import RecurringSearchService
from job_apply_pro.storage.models import ApplicationRow, CandidateProfileRow, JobRow
from job_apply_pro.storage.recurring_search_repository import RecurringSearchRepository
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository
from test_search_execution import Browser, captured, opened, setup
from test_search_policy import PROFILE
from test_search_policy import repository as repository


class Clock(datetime):
    current = datetime(2026, 11, 7, 10, 0, tzinfo=UTC)

    @classmethod
    def now(cls, tz: Any = None) -> Self:
        return cls.fromtimestamp(cls.current.timestamp(), tz)


@pytest.fixture
def configured(
    repository: SearchPolicyRepository,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> tuple[RecurringSearchService, Browser, RecurringSearchGrant]:
    Clock.current = datetime.now(UTC).replace(hour=10, minute=0, second=0, microsecond=0)
    for module in (
        "job_apply_pro.services.search_execution",
        "job_apply_pro.services.recurring_search",
        "job_apply_pro.storage.recurring_search_repository",
        "job_apply_pro.storage.search_execution_repository",
        "test_search_execution",
    ):
        monkeypatch.setattr(module + ".datetime", Clock)
    if getattr(request, "param", None) == "unknown":
        from job_apply_pro.domain.search_policy import SearchFilters
        from test_search_policy import policy

        monkeypatch.setattr(
            "test_search_execution.policy",
            lambda: policy().model_copy(update={"filters": SearchFilters(locations=("Anywhere",))}),
        )
    search, browser = setup(repository)
    result = captured(search, opened(search))
    search.close(PROFILE, result.id)
    store = RecurringSearchRepository(
        repository._session_factory, search.repository.cipher, search.repository.runtime_epoch
    )
    service = RecurringSearchService(store, browser)
    grant = service.preview(
        PROFILE,
        RecurringSearchCommand(
            source_execution_id=result.id,
            time_zone="UTC",
            hour=11,
            expires_at=Clock.current + timedelta(days=7),
        ),
    )
    return service, browser, grant


def approve(service: RecurringSearchService, grant: RecurringSearchGrant) -> RecurringSearchGrant:
    return service.approve(
        PROFILE,
        grant.id,
        RecurringSearchApproval(
            expected_revision=grant.revision,
            expected_review_fingerprint=grant.review_fingerprint,
            confirmation_phrase="ALLOW RECURRING READ ONLY SEARCH",
        ),
    )


def due() -> None:
    Clock.current = Clock.current.replace(hour=11)


def test_explicit_approval_then_durable_changed_pages_and_dedup(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
) -> None:
    service, browser, preview = configured
    assert service.tick() == []
    grant = approve(service, preview)
    assert grant.review_fingerprint == recurring_search_review_fingerprint(grant)
    due()
    first = service.tick()
    assert len(first) == 1 and first[0].state == "COMPLETED", first
    assert first[0].listings[0].disposition == "NEW_ELIGIBLE"
    assert service.tick() == []
    Clock.current += timedelta(days=1)
    browser.change = {"page_fingerprint": "new-listing-page"}
    second = service.tick()
    assert second[0].state == "COMPLETED", second
    assert second[0].page_fingerprint == "new-listing-page"
    assert second[0].listings[0].disposition == "DUPLICATE"
    assert first[0].scope.browser_session_id != second[0].scope.browser_session_id
    assert len(service.repository.occurrences(PROFILE)) == 2
    with service.repository._session_factory() as session:
        assert session.scalar(select(func.count()).select_from(ApplicationRow)) == 0
        assert session.scalar(select(func.count()).select_from(JobRow)) == 0


@pytest.mark.parametrize(
    "change",
    [
        {"modals": ["challenge"]},
        {"page_type": "LOGIN"},
        {"url": "https://www.linkedin.com/jobs/search?changed=1"},
        {
            "authority_context": BrowserAuthorityContext(
                browser_context_id="a" * 43,
                account_context_fingerprint="f" * 64,
                current_url_fingerprint="c" * 64,
            )
        },
        {"structured_job_postings_complete": False},
        {"private_context": None, "authority_context": None},
    ],
)
def test_changed_account_challenges_navigation_hold(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant], change: dict[str, Any]
) -> None:
    service, browser, preview = configured
    approve(service, preview)
    browser.change = change
    due()
    results = service.tick()
    assert results[0].state == "HELD", results
    assert results[0].listings == []
    assert service.repository.get_grant(PROFILE, preview.id).state == "HELD"
    assert service.tick() == []


@pytest.mark.parametrize("action", ["PAUSE", "REVOKE"])
def test_pause_revoke_no_launch_no_resume_shortcut(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant], action: str
) -> None:
    service, browser, preview = configured
    grant = approve(service, preview)
    service.control(
        PROFILE,
        grant.id,
        RecurringSearchControl.model_validate(
            {"expected_revision": grant.revision, "action": action}
        ),
    )
    due()
    assert service.tick() == []
    assert browser.opens == 1
    with pytest.raises(RuntimeError):
        approve(service, preview)


@pytest.mark.parametrize("during", ["pause", "disable", "policy", "candidate"])
def test_mid_observation_changes_prevent_result_commit(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant], during: str
) -> None:
    service, browser, preview = configured
    grant = approve(service, preview)

    def change() -> None:
        if during == "pause":
            service.control(
                PROFILE,
                grant.id,
                RecurringSearchControl(expected_revision=grant.revision, action="PAUSE"),
            )
        elif during == "disable":
            service.enabled = lambda _: False
        elif during == "policy":
            stored, _ = service.repository.resolve(PROFILE, grant.schedule.search_policies[0])
            service.repository.save_policy(
                stored.policy.model_copy(update={"enabled": False}), stored.revision
            )
        else:
            with service.repository._transaction() as session:
                row = session.get(CandidateProfileRow, str(PROFILE))
                assert row
                row.display_name = "Changed candidate"

    browser.during_observe = change
    due()
    result = service.tick()[0]
    assert result.state == "HELD" and not result.listings


@pytest.mark.parametrize("mode", ["uncertain", "restart", "expired", "budget", "disabled"])
def test_restart_uncertainty_expiry_budgets_fail_closed(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant], mode: str
) -> None:
    service, browser, preview = configured
    grant = approve(service, preview)
    due()
    if mode == "uncertain":
        browser.fail = True
        result = service.tick()[0]
        assert result.state == "UNCERTAIN"
        assert service.tick() == []
        assert browser.opens == 2
    elif mode == "restart":
        service.repository.runtime_epoch = "x" * 43
        assert service.tick() == []
        assert service.repository.get_grant(PROFILE, grant.id).state == "HELD"
    elif mode == "expired":
        Clock.current += timedelta(days=8)
        assert service.tick() == []
        assert service.repository.get_grant(PROFILE, grant.id).state == "EXHAUSTED"
    elif mode == "disabled":
        service.enabled = lambda _: False
        assert service.tick() == []
        assert browser.opens == 1
    else:
        for _ in range(grant.max_runs):
            assert service.tick()[0].state == "COMPLETED"
            Clock.current += timedelta(days=1)
        assert service.tick() == []
        assert service.repository.get_grant(PROFILE, grant.id).state == "EXHAUSTED"


def test_claimed_occurrence_survives_restart_and_cannot_replay(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
) -> None:
    service, browser, preview = configured
    grant = approve(service, preview)
    due()
    occurrence = service.repository.claim(grant, Clock.current)
    assert occurrence is not None
    with pytest.raises(RuntimeError, match="Prior account"):
        service.repository.claim(grant, Clock.current)
    assert service.tick() == []
    assert browser.opens == 1
    assert service.repository.occurrences(PROFILE)[0].state == "CLAIMED"


def test_wrong_profile_and_strict_commands(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
) -> None:
    service, _, preview = configured
    with pytest.raises(LookupError):
        service.repository.get_grant(uuid4(), preview.id)
    with pytest.raises(ValidationError):
        RecurringSearchApproval.model_validate(
            {
                "expected_revision": 1,
                "expected_review_fingerprint": "a" * 64,
                "confirmation_phrase": "APPROVE APPLICATION",
            }
        )
    with pytest.raises(ValidationError):
        RecurringSearchCommand(
            source_execution_id=preview.source_execution_id,
            time_zone="UTC",
            hour=1,
            expires_at=Clock.current,
            max_runs=1000,
        )


def test_claimed_domain_cannot_contain_terminal_evidence(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
) -> None:
    service, _, preview = configured
    grant = approve(service, preview)
    due()
    occurrence = service.repository.claim(grant, Clock.current)
    assert occurrence
    for changes in (
        {"completed_at": Clock.current},
        {"page_fingerprint": "invented"},
        {"hold_reason": "invented"},
    ):
        with pytest.raises(ValidationError):
            RecurringSearchOccurrence.model_validate({**occurrence.model_dump(), **changes})


def test_no_catchup_or_execution_of_preapproval_slot(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
) -> None:
    service, browser, preview = configured
    approve(service, preview)
    Clock.current += timedelta(days=1)
    # Yesterday's missed 11:00 is not replayed today at 10:00.
    assert service.tick() == []
    assert browser.opens == 1


@pytest.mark.parametrize(("title", "expected"), [("Accountant", "NO_MATCH")])
def test_filter_nonmatches_and_unknowns_are_durable(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
    title: str,
    expected: str,
) -> None:
    from job_apply_pro.domain.browser import BrowserStructuredJobPosting
    from test_search_policy import ORIGIN

    service, browser, preview = configured
    approve(service, preview)
    browser.change = {
        "structured_job_postings": [
            BrowserStructuredJobPosting(
                title=title,
                employer="Fixture",
                source_url=ORIGIN + "/jobs/view/456",
                description="Python",
            )
        ]
    }
    due()
    result = service.tick()[0]
    assert result.state == "COMPLETED"
    assert result.listings[0].disposition == expected
    assert not result.listings[0].assessment.eligible
    assert service.repository.occurrences(PROFILE)[0] == result


def test_concurrent_claim_is_committed_once(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    service, _, preview = configured
    grant = approve(service, preview)
    due()

    def claim() -> RecurringSearchOccurrence | None:
        try:
            return service.repository.claim(grant, Clock.current)
        except RuntimeError:
            return None

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: claim(), range(2)))
    assert sum(value is not None for value in results) == 1
    assert len(service.repository.occurrences(PROFILE)) == 1


def test_authenticated_routes_validate_native_review_and_history(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient

    from job_apply_pro.api.routes.recurring_search import (
        get_recurring_search_repository,
        get_recurring_search_service,
    )
    from job_apply_pro.config import get_settings
    from job_apply_pro.main import create_app

    service, _, preview = configured
    monkeypatch.setenv("JAP_API_TOKEN", "synthetic-test-token")
    get_settings.cache_clear()
    app = create_app()
    app.dependency_overrides[get_recurring_search_repository] = lambda: service.repository
    app.dependency_overrides[get_recurring_search_service] = lambda: service
    try:
        client = TestClient(app, headers={"X-Job-Apply-Pro-Token": "synthetic-test-token"})
        url = f"/api/v1/search/profiles/{PROFILE}/recurring"
        assert client.get(url, headers={"X-Job-Apply-Pro-Token": "wrong"}).status_code == 401
        assert client.get(url).json()[0]["id"] == str(preview.id)
        payload = {
            "expected_revision": preview.revision,
            "expected_review_fingerprint": preview.review_fingerprint,
            "confirmation_phrase": "ALLOW RECURRING READ ONLY SEARCH",
        }
        assert (
            client.post(
                url + f"/{preview.id}/approve", json={**payload, "unexpected": True}
            ).status_code
            == 422
        )
        response = client.post(url + f"/{preview.id}/approve", json=payload)
        assert response.status_code == 200, response.text
        assert response.json()["state"] == "ACTIVE"
        assert client.post(url + f"/{preview.id}/approve", json=payload).status_code == 409
        due()
        service.tick()
        history = client.get(url + f"/{preview.id}/occurrences")
        assert history.status_code == 200 and history.json()[0]["state"] == "COMPLETED"
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize("configured", ["unknown"], indirect=True)
def test_missing_required_location_is_durable_unknown(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
) -> None:
    service, _, preview = configured
    approve(service, preview)
    due()
    result = service.tick()[0]
    assert result.state == "COMPLETED"
    assert result.listings[0].disposition == "UNKNOWN"
    assert result.listings[0].assessment.eligible is False


def test_shared_candidate_daily_cap_and_cross_policy_dedup(
    configured: tuple[RecurringSearchService, Browser, RecurringSearchGrant],
) -> None:
    from job_apply_pro.domain.search_execution import SearchOpenApproval, SearchOpenCommand
    from job_apply_pro.domain.search_policy import SearchPolicyReference
    from job_apply_pro.services.search_execution import SearchExecutionService

    service, browser, preview = configured
    approve(service, preview)
    from job_apply_pro.storage.search_execution_repository import SearchExecutionRepository

    search = SearchExecutionService(
        SearchExecutionRepository(
            service.repository._session_factory,
            service.repository.cipher,
            service.repository.runtime_epoch,
        ),
        browser,
    )
    for _ in range(20):
        policy = preview.scope.policy.policy.model_copy(update={"id": uuid4()})
        service.repository.save_policy(policy, 0)
        open_preview = search.preview_open(
            PROFILE,
            SearchOpenCommand(reference=SearchPolicyReference(policy_id=policy.id, revision=1)),
        )
        source = search.open(
            PROFILE,
            open_preview.id,
            SearchOpenApproval(
                expected_review_fingerprint=open_preview.open_review_fingerprint,
                confirmation_phrase="OPEN EXACT SAVED SEARCH",
            ),
        )
        result = captured(search, source)
        search.close(PROFILE, result.id)
        grant = service.preview(
            PROFILE,
            RecurringSearchCommand(
                source_execution_id=result.id,
                time_zone="UTC",
                hour=11,
                expires_at=Clock.current + timedelta(days=7),
            ),
        )
        approve(service, grant)
    due()
    results = service.tick()
    assert len(results) == 20 and all(result.state == "COMPLETED" for result in results)
    assert sum(result.listings[0].disposition == "NEW_ELIGIBLE" for result in results) == 1
    assert service.tick() == []
    assert len(service.repository.occurrences(PROFILE)) == 20
    assert browser.opens == 41
