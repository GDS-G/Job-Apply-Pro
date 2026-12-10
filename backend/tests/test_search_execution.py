from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import func, select

from job_apply_pro.domain.browser import (
    BrowserAuthorityContext,
    BrowserProfileSnapshot,
    BrowserProfileState,
    BrowserSessionSnapshot,
    BrowserSessionState,
    BrowserStructuredJobPosting,
)
from job_apply_pro.domain.search_execution import (
    SearchAccountApproval,
    SearchExecutionView,
    SearchOpenApproval,
    SearchOpenCommand,
    SearchSessionAuthority,
    SearchSessionScope,
)
from job_apply_pro.domain.search_policy import SearchFilters, SearchPolicyReference
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.security.keys import StaticKeyProvider
from job_apply_pro.services.search_execution import SearchExecutionService
from job_apply_pro.storage.models import ApplicationRow, CandidateSearchExecutionRow, JobRow
from job_apply_pro.storage.search_execution_repository import SearchExecutionRepository
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository
from test_board_adapters import control, observation
from test_search_policy import ORIGIN, PROFILE, binding, browser_profile, policy
from test_search_policy import repository as repository


class Browser:
    def __init__(self) -> None:
        self.profile = browser_profile()
        self.session: BrowserSessionSnapshot | None = None
        self.opens = 0
        self.observes = 0
        self.fail = False
        self.change: dict[str, Any] = {}
        self.during_observe: Callable[[], object] | None = None

    def list_profiles(self) -> list[BrowserProfileSnapshot]:
        return [self.profile]

    def list_sessions(self, workflow_id: str | None = None) -> list[BrowserSessionSnapshot]:
        return [self.session] if self.session else []

    def create_search_session(
        self, scope: SearchSessionScope, authority: SearchSessionAuthority
    ) -> BrowserSessionSnapshot:
        authority.validate_search_session(scope)
        self.opens += 1
        if self.fail:
            raise TimeoutError("Synthetic lost response")
        now = datetime.now(UTC)
        captured = observation(
            scope.policy.policy.portal,
            url=scope.policy.policy.saved_search_url,
            observed_at=now,
            authority_context=BrowserAuthorityContext(
                browser_context_id="a" * 43,
                account_context_fingerprint="b" * 64,
                current_url_fingerprint="c" * 64,
            ),
            structured_job_postings_complete=True,
            structured_job_postings=[
                BrowserStructuredJobPosting(
                    title="Engineer",
                    employer="Synthetic",
                    source_url=ORIGIN + "/jobs/view/123",
                    description="Python",
                )
            ],
        )
        self.session = BrowserSessionSnapshot(
            id=str(scope.browser_session_id),
            workflow_id=scope.workflow_id,
            engine=scope.account.binding.browser_engine,
            profile_name=scope.account.binding.browser_profile_name,
            state=BrowserSessionState.ACTIVE,
            current_url=captured.url,
            allowed_origins=list(scope.account.binding.allowed_origins),
            observation=captured,
            action_count=0,
            created_at=now,
            updated_at=now,
        )
        self.profile = self.profile.model_copy(update={"state": BrowserProfileState.ACTIVE})
        return self.session

    def get_session(self, session_id: str) -> BrowserSessionSnapshot:
        assert self.session and self.session.id == session_id
        return self.session

    def observe(self, session_id: str) -> BrowserSessionSnapshot:
        self.observes += 1
        assert self.session and self.session.observation
        captured = self.session.observation.model_copy(
            update={"sequence": self.observes + 1, "observed_at": datetime.now(UTC), **self.change}
        )
        self.session = self.session.model_copy(update={"observation": captured})
        if self.during_observe:
            self.during_observe()
        return self.session

    def stop(self, session_id: str) -> BrowserSessionSnapshot:
        assert self.session and self.session.id == session_id
        self.session = self.session.model_copy(update={"state": BrowserSessionState.STOPPED})
        self.profile = self.profile.model_copy(update={"state": BrowserProfileState.AVAILABLE})
        return self.session


def setup(repository: SearchPolicyRepository) -> tuple[SearchExecutionService, Browser]:
    repository.save_binding(binding(), 0)
    repository.save_policy(
        policy().model_copy(
            update={"saved_search_url": ORIGIN + "/jobs/search?keywords=Python%20Engineer"}
        ),
        0,
    )
    store = SearchExecutionRepository(
        repository._session_factory, SensitiveDataCipher(StaticKeyProvider(b"s" * 32)), "r" * 43
    )
    browser = Browser()
    return SearchExecutionService(store, browser), browser


def opened(service: SearchExecutionService) -> SearchExecutionView:
    preview = service.preview_open(
        PROFILE,
        SearchOpenCommand(reference=SearchPolicyReference(policy_id=policy().id, revision=1)),
    )
    result = service.open(
        PROFILE,
        preview.id,
        SearchOpenApproval(
            expected_review_fingerprint=preview.open_review_fingerprint,
            confirmation_phrase="OPEN EXACT SAVED SEARCH",
        ),
    )
    assert result.state == "AWAITING_ACCOUNT", result
    return result


def captured(
    service: SearchExecutionService, execution: SearchExecutionView
) -> SearchExecutionView:
    review = service.preview_account(PROFILE, execution.id)
    assert review.account_review
    return service.capture(
        PROFILE,
        execution.id,
        SearchAccountApproval(
            expected_review_fingerprint=review.account_review.review_fingerprint,
            confirmation_phrase="CAPTURE REVIEWED SEARCH ACCOUNT",
        ),
    )


def test_two_native_reviews_open_exact_query_and_persist_without_fake_jobs(
    repository: SearchPolicyRepository,
) -> None:
    service, browser = setup(repository)
    execution = opened(service)
    assert browser.opens == 1 and browser.observes == 0
    with pytest.raises(RuntimeError):
        service.capture(
            PROFILE,
            execution.id,
            SearchAccountApproval(
                expected_review_fingerprint="0" * 64,
                confirmation_phrase="CAPTURE REVIEWED SEARCH ACCOUNT",
            ),
        )
    result = captured(service, execution)
    assert result.state == "COMPLETED" and result.result
    assert result.result.source_url.endswith("?keywords=Python%20Engineer")
    assert result.result.applications_created == 0 and len(result.result.listings) == 1
    assert result.result.listings[0].assessment.eligible
    assert browser.observes == 2
    assert service.repository.get(PROFILE, execution.id).result == result.result
    with repository._session_factory() as session:
        assert session.scalar(select(func.count()).select_from(ApplicationRow)) == 0
        assert session.scalar(select(func.count()).select_from(JobRow)) == 0
        stored = session.get(CandidateSearchExecutionRow, str(execution.id))
        assert (
            stored
            and "keywords" not in stored.encrypted_payload
            and "Python" not in stored.encrypted_payload
        )
    service.close(PROFILE, execution.id)
    assert browser.session and browser.session.state == "STOPPED"


def test_replay_and_cross_candidate_fail_before_browser(repository: SearchPolicyRepository) -> None:
    service, browser = setup(repository)
    execution = opened(service)
    approval = SearchOpenApproval(
        expected_review_fingerprint=execution.open_review_fingerprint,
        confirmation_phrase="OPEN EXACT SAVED SEARCH",
    )
    for candidate in (PROFILE, UUID(int=99)):
        with pytest.raises((RuntimeError, LookupError)):
            service.open(candidate, execution.id, approval)
    captured(service, execution)
    with pytest.raises(RuntimeError):
        captured(service, execution)
    assert browser.opens == 1 and browser.observes == 2


def test_unknowns_and_redacted_pagination_are_explicit_holds(
    repository: SearchPolicyRepository,
) -> None:
    service, browser = setup(repository)
    saved = service.repository.configuration(PROFILE).policies[0]
    service.repository.save_policy(
        saved.policy.model_copy(update={"filters": SearchFilters(remote=True), "max_pages": 2}), 1
    )
    preview = service.preview_open(
        PROFILE,
        SearchOpenCommand(reference=SearchPolicyReference(policy_id=policy().id, revision=2)),
    )
    execution = service.open(
        PROFILE,
        preview.id,
        SearchOpenApproval(
            expected_review_fingerprint=preview.open_review_fingerprint,
            confirmation_phrase="OPEN EXACT SAVED SEARCH",
        ),
    )
    assert browser.session and browser.session.observation
    posting = browser.session.observation.structured_job_postings[0]
    browser.change = {
        "structured_job_postings": [posting, posting],
        "controls": [
            control(
                "next", "Next", tag="a", resolved_href=ORIGIN + "/jobs/search", href_has_query=True
            )
        ],
    }
    result = captured(service, execution)
    assert result.result and len(result.result.listings) == 1
    assert result.result.listings[0].assessment.outcome == "UNKNOWN"
    assert result.result.holds == ["UNKNOWN_FILTER_EVIDENCE", "PAGINATION_NOT_AUTHORIZED"]
    assert result.result.truncated and browser.opens == 1


@pytest.mark.parametrize(
    "change",
    [
        {"page_fingerprint": "changed"},
        {
            "authority_context": BrowserAuthorityContext(
                browser_context_id="z" * 43,
                account_context_fingerprint="b" * 64,
                current_url_fingerprint="c" * 64,
            )
        },
        {
            "authority_context": BrowserAuthorityContext(
                browser_context_id="a" * 43,
                account_context_fingerprint="f" * 64,
                current_url_fingerprint="c" * 64,
            )
        },
        {"url": ORIGIN + "/jobs/search?keywords=other"},
        {"structured_job_postings_complete": False},
        {"structured_job_postings": []},
    ],
)
def test_account_page_or_evidence_drift_holds_without_eligible_results(
    repository: SearchPolicyRepository, change: dict[str, Any]
) -> None:
    service, browser = setup(repository)
    execution = opened(service)
    preview = service.preview_account(PROFILE, execution.id)
    assert preview.account_review
    browser.change = change
    result = service.capture(
        PROFILE,
        execution.id,
        SearchAccountApproval(
            expected_review_fingerprint=preview.account_review.review_fingerprint,
            confirmation_phrase="CAPTURE REVIEWED SEARCH ACCOUNT",
        ),
    )
    assert result.state == "HELD" and result.result is None
    assert browser.opens == 1


def test_policy_change_during_capture_is_held(repository: SearchPolicyRepository) -> None:
    service, browser = setup(repository)
    execution = opened(service)
    preview = service.preview_account(PROFILE, execution.id)
    saved = service.repository.configuration(PROFILE).policies[0]
    assert preview.account_review
    browser.during_observe = lambda: service.repository.save_policy(
        saved.policy.model_copy(update={"enabled": False}), 1
    )
    result = service.capture(
        PROFILE,
        execution.id,
        SearchAccountApproval(
            expected_review_fingerprint=preview.account_review.review_fingerprint,
            confirmation_phrase="CAPTURE REVIEWED SEARCH ACCOUNT",
        ),
    )
    assert result.state == "HELD" and result.result is None


def test_lost_launch_does_not_retry_or_release_admission(
    repository: SearchPolicyRepository,
) -> None:
    service, browser = setup(repository)
    browser.fail = True
    preview = service.preview_open(
        PROFILE,
        SearchOpenCommand(reference=SearchPolicyReference(policy_id=policy().id, revision=1)),
    )
    result = service.open(
        PROFILE,
        preview.id,
        SearchOpenApproval(
            expected_review_fingerprint=preview.open_review_fingerprint,
            confirmation_phrase="OPEN EXACT SAVED SEARCH",
        ),
    )
    assert result.state == "UNCERTAIN" and browser.opens == 1
    with pytest.raises(RuntimeError):
        opened(service)
    assert browser.opens == 1


def test_restart_invalidates_review_without_rewriting_history(
    repository: SearchPolicyRepository,
) -> None:
    service, browser = setup(repository)
    execution = opened(service)
    old = service.repository.get(PROFILE, execution.id)
    new_store = SearchExecutionRepository(
        repository._session_factory, service.repository.cipher, "n" * 43
    )
    new_service = SearchExecutionService(new_store, browser)
    assert new_service.view(old).state == "HELD"
    assert new_store.get(PROFILE, execution.id) == old
    with pytest.raises(RuntimeError):
        new_service.preview_account(PROFILE, execution.id)
    assert browser.observes == 0


def test_profile_busy_or_origin_expansion_is_not_generic_authority(
    repository: SearchPolicyRepository,
) -> None:
    service, browser = setup(repository)
    for changes in (
        {"state": "ACTIVE"},
        {"allowed_origins": [ORIGIN, "https://unreviewed.example"]},
    ):
        browser.profile = browser_profile().model_copy(update=changes)
        with pytest.raises(RuntimeError):
            opened(service)
    assert browser.opens == 0


def test_encrypted_header_tampering_is_rejected(repository: SearchPolicyRepository) -> None:
    service, _ = setup(repository)
    execution = opened(service)
    with repository._session_factory() as session:
        row = session.get(CandidateSearchExecutionRow, str(execution.id))
        assert row is not None
        row.browser_session_id = str(UUID(int=99))
        session.commit()
    with pytest.raises(RuntimeError, match="integrity"):
        service.repository.get(PROFILE, execution.id)


def test_paused_candidate_cannot_open_or_refresh_account(
    repository: SearchPolicyRepository,
) -> None:
    from job_apply_pro.storage.models import CandidateProfileRow

    service, browser = setup(repository)
    execution = opened(service)
    with repository._session_factory() as session:
        candidate = session.get(CandidateProfileRow, str(PROFILE))
        assert candidate is not None
        candidate.status = "ARCHIVED"
        session.commit()
    with pytest.raises(RuntimeError, match="Candidate is not active"):
        service.preview_account(PROFILE, execution.id)
    assert browser.observes == 0


def test_stale_cached_capture_can_be_refreshed_only_for_new_account_review(
    repository: SearchPolicyRepository,
) -> None:
    from datetime import timedelta

    service, browser = setup(repository)
    execution = opened(service)
    assert browser.session and browser.session.observation
    old = browser.session.observation
    browser.session = browser.session.model_copy(
        update={
            "observation": old.model_copy(
                update={"observed_at": datetime.now(UTC) - timedelta(minutes=6)}
            )
        }
    )
    review = service.preview_account(PROFILE, execution.id)
    assert review.account_review and browser.observes == 1


def test_timestamp_header_corruption_is_rejected(repository: SearchPolicyRepository) -> None:
    from datetime import timedelta

    service, _ = setup(repository)
    execution = opened(service)
    with repository._session_factory() as session:
        row = session.get(CandidateSearchExecutionRow, str(execution.id))
        assert row is not None
        row.updated_at += timedelta(seconds=1)
        session.commit()
    with pytest.raises(RuntimeError, match="integrity"):
        service.repository.get(PROFILE, execution.id)
