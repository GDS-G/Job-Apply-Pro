"""Native-reviewed, one-page real browser search. No application executor or scheduler."""

import hashlib
import json
import secrets
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Protocol
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from job_apply_pro.domain.board_adapters import BoardStage
from job_apply_pro.domain.browser import (
    BrowserProfileSnapshot,
    BrowserSessionSnapshot,
    BrowserSessionState,
)
from job_apply_pro.domain.search_execution import (
    LiveSearchResult,
    SearchAccountApproval,
    SearchAccountReview,
    SearchExecutionRecord,
    SearchExecutionState,
    SearchExecutionView,
    SearchOpenApproval,
    SearchOpenCommand,
    SearchResultListing,
    SearchSessionAuthority,
    SearchSessionScope,
)
from job_apply_pro.domain.search_policy import ProviderAccountBinding, SearchPolicy, exact_origin
from job_apply_pro.portals.board_adapters import BoardAdapter, BoardAdapterError
from job_apply_pro.services.browser_runtime import BrowserPolicyError, BrowserSessionStateError
from job_apply_pro.services.search_discovery import ObservedSearchPage, validate_browser_binding
from job_apply_pro.services.search_filtering import assess_filters
from job_apply_pro.services.search_observation import observe_search_page
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.search_execution_repository import SearchExecutionRepository

# Ephemeral review authority never survives service-process restart or a restore.
RUNTIME_EPOCH = secrets.token_urlsafe(32)


def fingerprint(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class SearchBrowser(Protocol):
    def list_profiles(self) -> Sequence[BrowserProfileSnapshot]: ...
    def list_sessions(self, workflow_id: str | None = None) -> list[BrowserSessionSnapshot]: ...
    def create_search_session(
        self, scope: SearchSessionScope, authority: SearchSessionAuthority
    ) -> BrowserSessionSnapshot: ...
    def get_session(self, session_id: str) -> BrowserSessionSnapshot: ...
    def observe(self, session_id: str) -> BrowserSessionSnapshot: ...
    def stop(self, session_id: str) -> BrowserSessionSnapshot: ...


def _review_identity(session: BrowserSessionSnapshot) -> dict[str, object]:
    observation = session.observation
    if observation is None or observation.authority_context is None:
        raise RecurringWorkflowConflictError("Worker account context is unavailable")
    return {
        "authority_context": observation.authority_context.model_dump(mode="json"),
        "source_url": observation.url,
        "page_fingerprint": observation.page_fingerprint,
    }


class LiveSearchObserver:
    """One-use production SearchObserver backed only by an exact reviewed real session."""

    def __init__(
        self,
        scope: SearchSessionScope,
        review: SearchAccountReview,
        capture: Callable[[], BrowserSessionSnapshot],
    ):
        self.scope, self.review, self.capture = scope, review, capture
        self.used = False
        self.session: BrowserSessionSnapshot | None = None

    def observe(
        self,
        policy: SearchPolicy,
        binding: ProviderAccountBinding,
        url: str,
        remaining_results: int,
    ) -> ObservedSearchPage:
        if (
            self.used
            or policy != self.scope.policy.policy
            or binding != self.scope.account.binding
            or url != policy.saved_search_url
            or not 0 < remaining_results <= policy.max_results
        ):
            raise RecurringWorkflowConflictError("Observer is outside its exact one-page scope")
        self.used = True
        session = self.capture()
        observation = session.observation
        if observation is None or _review_identity(session) != {
            "authority_context": self.review.authority_context.model_dump(mode="json"),
            "source_url": self.review.source_url,
            "page_fingerprint": self.review.page_fingerprint,
        }:
            raise RecurringWorkflowConflictError("Search account or page changed after review")
        if not observation.structured_job_postings:
            raise BoardAdapterError("No qualified listing or empty-result evidence is available")
        self.session = session
        return observe_search_page(
            observation, binding, now=datetime.now(UTC), first_page_only=True
        )


def execution_view(record: SearchExecutionRecord, runtime_epoch: str) -> SearchExecutionView:
    data = record.model_dump(
        exclude={"runtime_epoch", "profile_fingerprint", "created_at", "updated_at"}
    )
    if record.runtime_epoch != runtime_epoch and record.state not in {
        SearchExecutionState.COMPLETED,
        SearchExecutionState.HELD,
        SearchExecutionState.UNCERTAIN,
    }:
        data.update(
            state=SearchExecutionState.HELD, hold_reason="PRIOR_RUNTIME_REQUIRES_NEW_REVIEW"
        )
    return SearchExecutionView.model_validate(data)


class SearchExecutionService:
    def __init__(self, repository: SearchExecutionRepository, browser: SearchBrowser):
        self.repository, self.browser = repository, browser

    def view(self, record: SearchExecutionRecord) -> SearchExecutionView:
        return execution_view(record, self.repository.runtime_epoch)

    def _replace(self, record: SearchExecutionRecord, **changes: object) -> SearchExecutionRecord:
        value = SearchExecutionRecord.model_validate(
            {
                **record.model_dump(),
                "revision": record.revision + 1,
                "updated_at": datetime.now(UTC),
                **changes,
            }
        )
        return self.repository.replace(record, value)

    def _profile(
        self, binding: ProviderAccountBinding, *, active: bool = False
    ) -> BrowserProfileSnapshot:
        matches = [
            p
            for p in self.browser.list_profiles()
            if p.engine == binding.browser_engine and p.profile_name == binding.browser_profile_name
        ]
        if not active:
            validate_browser_binding(binding, matches)
        if (
            len(matches) != 1
            or set(matches[0].allowed_origins) != set(binding.allowed_origins)
            or (active and matches[0].state != "ACTIVE")
        ):
            raise RecurringWorkflowConflictError("Exact search browser profile lifecycle changed")
        return matches[0]

    def preview_open(self, profile_id: UUID, command: SearchOpenCommand) -> SearchExecutionView:
        stored, account = self.repository.resolve(profile_id, command.reference)
        policy, binding = stored.policy, account.binding
        if policy.saved_search_url is None:
            raise ValueError("Greenhouse API collection is not this browser search operation")
        adapter = BoardAdapter(policy.portal)
        parsed = urlsplit(policy.saved_search_url)
        if parsed.hostname not in adapter.spec.hosts or parsed.path.rstrip("/") not in {
            p.rstrip("/") for p in adapter.spec.search_paths
        }:
            raise ValueError("A supported provider saved-search URL is required")
        profile = self._profile(binding)
        now = datetime.now(UTC)
        scope = SearchSessionScope(
            execution_id=uuid4(),
            profile_id=profile_id,
            browser_session_id=uuid4(),
            policy=stored,
            account=account,
        )
        profile_fp = fingerprint(profile.model_dump(mode="json"))
        expiry = now + timedelta(minutes=5)
        record = SearchExecutionRecord(
            id=scope.execution_id,
            profile_id=profile_id,
            revision=1,
            state=SearchExecutionState.PREPARED,
            scope=scope,
            runtime_epoch=self.repository.runtime_epoch,
            profile_fingerprint=profile_fp,
            open_review_fingerprint=fingerprint(
                {
                    "scope": scope.model_dump(mode="json"),
                    "profile": profile_fp,
                    "expires_at": expiry.isoformat(),
                    "operation": "OPEN_EXACT_SAVED_SEARCH",
                }
            ),
            created_at=now,
            updated_at=now,
            expires_at=expiry,
        )
        self.repository.create(record)
        return self.view(record)

    def open(
        self, profile_id: UUID, execution_id: UUID, approval: SearchOpenApproval
    ) -> SearchExecutionView:
        record = self.repository.get(profile_id, execution_id)
        self.repository.require_current(record)
        if (
            record.state != SearchExecutionState.PREPARED
            or record.expires_at <= datetime.now(UTC)
            or approval.expected_review_fingerprint != record.open_review_fingerprint
            or fingerprint(self._profile(record.scope.account.binding).model_dump(mode="json"))
            != record.profile_fingerprint
        ):
            raise RecurringWorkflowConflictError(
                "Exact saved-search open review changed or expired"
            )
        record = self._replace(record, state=SearchExecutionState.OPENING)
        try:
            session = self.browser.create_search_session(record.scope, self.repository)
        except (BrowserPolicyError, BrowserSessionStateError):
            return self.view(
                self._replace(
                    record, state=SearchExecutionState.HELD, hold_reason="SEARCH_LAUNCH_POLICY_HOLD"
                )
            )
        except Exception:
            # Do not retry an uncertain launch, including after process restart.
            return self.view(
                self._replace(
                    record,
                    state=SearchExecutionState.UNCERTAIN,
                    hold_reason="SEARCH_LAUNCH_OUTCOME_UNCERTAIN",
                )
            )
        try:
            self._validate_session(record, session)
            self.repository.require_current(record)
        except (ValueError, RuntimeError):
            return self.view(
                self._replace(
                    record,
                    state=SearchExecutionState.HELD,
                    hold_reason="SEARCH_LAUNCH_CONTEXT_CHANGED",
                )
            )
        return self.view(self._replace(record, state=SearchExecutionState.AWAITING_ACCOUNT))

    def _validate_session(
        self,
        record: SearchExecutionRecord,
        session: BrowserSessionSnapshot,
        *,
        require_fresh: bool = True,
    ) -> None:
        scope, observation = record.scope, session.observation
        binding = scope.account.binding
        self._profile(binding, active=True)
        active = [
            s
            for s in self.browser.list_sessions()
            if s.engine == binding.browser_engine
            and s.profile_name == binding.browser_profile_name
            and s.state
            in {
                BrowserSessionState.STARTING,
                BrowserSessionState.ACTIVE,
                BrowserSessionState.USER_TAKEOVER,
            }
        ]
        now = datetime.now(UTC)
        if (
            len(active) != 1
            or active[0].id != str(scope.browser_session_id)
            or session.id != str(scope.browser_session_id)
            or session.workflow_id != scope.workflow_id
            or session.engine != binding.browser_engine
            or session.profile_name != binding.browser_profile_name
            or set(session.allowed_origins) != set(binding.allowed_origins)
            or session.state not in {BrowserSessionState.ACTIVE, BrowserSessionState.USER_TAKEOVER}
            or observation is None
            or observation.private_context is not None
            or observation.authority_context is None
            or observation.authority_context.current_url_fingerprint is None
            or observation.url != scope.policy.policy.saved_search_url
            or session.current_url != observation.url
            or observation.origin != exact_origin(observation.url)
            or (
                require_fresh
                and (
                    observation.observed_at > now
                    or now - observation.observed_at > timedelta(minutes=5)
                )
            )
            or observation.modals
        ):
            raise RecurringWorkflowConflictError(
                "Exact reviewed search session context is unavailable"
            )

    def _capture(self, record: SearchExecutionRecord) -> BrowserSessionSnapshot:
        self.repository.require_current(record)
        self._validate_session(
            record,
            self.browser.get_session(str(record.scope.browser_session_id)),
            require_fresh=False,
        )
        session = self.browser.observe(str(record.scope.browser_session_id))
        self._validate_session(record, session)
        self.repository.require_current(record)
        return session

    def preview_account(self, profile_id: UUID, execution_id: UUID) -> SearchExecutionView:
        record = self.repository.get(profile_id, execution_id)
        if record.state != SearchExecutionState.AWAITING_ACCOUNT:
            raise RecurringWorkflowConflictError("Search is not awaiting account review")
        session = self._capture(record)
        observation = session.observation
        assert observation is not None and observation.authority_context is not None
        if (
            BoardAdapter(record.scope.policy.policy.portal).assess(observation).stage
            != BoardStage.SEARCH
        ):
            return self.view(
                self._replace(
                    record,
                    state=SearchExecutionState.HELD,
                    hold_reason="SEARCH_PAGE_REQUIRES_INTERVENTION",
                )
            )
        now = datetime.now(UTC)
        expiry = now + timedelta(minutes=5)
        review = SearchAccountReview(
            authority_context=observation.authority_context,
            source_url=observation.url,
            page_fingerprint=observation.page_fingerprint,
            page_title=observation.title[:500],
            observed_at=observation.observed_at,
            expires_at=expiry,
            review_fingerprint=fingerprint(
                {
                    "execution": str(record.id),
                    "revision": record.revision + 1,
                    "context": _review_identity(session),
                    "expires_at": expiry.isoformat(),
                    "operation": "CAPTURE_REVIEWED_SEARCH_ACCOUNT",
                }
            ),
        )
        return self.view(self._replace(record, account_review=review))

    def capture(
        self, profile_id: UUID, execution_id: UUID, approval: SearchAccountApproval
    ) -> SearchExecutionView:
        record = self.repository.get(profile_id, execution_id)
        self.repository.require_current(record)
        review = record.account_review
        if (
            record.state != SearchExecutionState.AWAITING_ACCOUNT
            or review is None
            or review.expires_at <= datetime.now(UTC)
            or review.review_fingerprint != approval.expected_review_fingerprint
        ):
            raise RecurringWorkflowConflictError("Exact search account review changed or expired")
        record = self._replace(record, state=SearchExecutionState.CAPTURING)
        observer = LiveSearchObserver(record.scope, review, lambda: self._capture(record))
        policy, binding = record.scope.policy.policy, record.scope.account.binding
        assert policy.saved_search_url is not None
        try:
            page = observer.observe(policy, binding, policy.saved_search_url, policy.max_results)
            session = observer.session
            assert session is not None and session.observation is not None
            observation = session.observation
            assert observation.authority_context is not None
            listings = [
                SearchResultListing(evidence=item, assessment=assess_filters(policy.filters, item))
                for item in page.listings[: policy.max_results]
            ]
            holds: list[str] = []
            if any(item.assessment.outcome.value == "UNKNOWN" for item in listings):
                holds.append("UNKNOWN_FILTER_EVIDENCE")
            pagination = policy.max_pages > 1 or any(
                (c.label or c.text).strip().casefold() in {"next", "next page"}
                for c in observation.controls
            )
            if pagination:
                holds.append("PAGINATION_NOT_AUTHORIZED")
            if len(page.listings) > policy.max_results:
                holds.append("RESULT_LIMIT")
            result = LiveSearchResult.model_validate(
                {
                    "policy_id": policy.id,
                    "policy_revision": record.scope.policy.revision,
                    "account_binding_id": binding.id,
                    "account_binding_revision": record.scope.account.revision,
                    "browser_session_id": record.scope.browser_session_id,
                    "browser_engine": binding.browser_engine,
                    "browser_profile_name": binding.browser_profile_name,
                    "source_url": page.source_url,
                    "page_fingerprint": page.page_fingerprint,
                    "captured_at": observation.observed_at,
                    "observation_sequence": observation.sequence,
                    "authority_context": observation.authority_context,
                    "listings": listings,
                    "truncated": pagination or len(page.listings) > policy.max_results,
                    "holds": holds,
                }
            )
            self.repository.require_current(record)
            return self.view(
                self._replace(record, state=SearchExecutionState.COMPLETED, result=result)
            )
        except Exception:
            # Read-only failures are held, never turned into empty or eligible results.
            return self.view(
                self._replace(
                    record,
                    state=SearchExecutionState.HELD,
                    hold_reason="SEARCH_CAPTURE_EVIDENCE_UNAVAILABLE",
                )
            )

    def close(self, profile_id: UUID, execution_id: UUID) -> SearchExecutionView:
        record = self.repository.get(profile_id, execution_id)
        session = self.browser.get_session(str(record.scope.browser_session_id))
        if session.workflow_id != record.scope.workflow_id:
            raise RecurringWorkflowConflictError("Search session ownership differs")
        if session.state in {BrowserSessionState.ACTIVE, BrowserSessionState.USER_TAKEOVER}:
            self.browser.stop(session.id)
        if record.state == SearchExecutionState.AWAITING_ACCOUNT:
            record = self._replace(
                record, state=SearchExecutionState.HELD, hold_reason="SEARCH_CLOSED_BY_USER"
            )
        return self.view(record)
