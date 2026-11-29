"""Executable app-lifetime recurring discovery, never application authority."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from job_apply_pro.domain.browser import BrowserSessionSnapshot, BrowserSessionState
from job_apply_pro.domain.recurring_search import (
    RecurringSearchApproval,
    RecurringSearchCommand,
    RecurringSearchControl,
    RecurringSearchGrant,
    RecurringSearchOccurrence,
    recurring_search_review_fingerprint,
)
from job_apply_pro.domain.recurring_workflows import DailyWorkflowSchedule
from job_apply_pro.domain.search_execution import SearchExecutionState, SearchResultListing
from job_apply_pro.domain.search_policy import SearchPolicyReference, exact_origin
from job_apply_pro.portals.board_adapters import BoardAdapter
from job_apply_pro.services.browser_runtime import BrowserPolicyError, BrowserSessionStateError
from job_apply_pro.services.search_discovery import validate_browser_binding
from job_apply_pro.services.search_execution import SearchBrowser
from job_apply_pro.services.search_filtering import assess_filters
from job_apply_pro.services.search_observation import observe_search_page
from job_apply_pro.storage.recurring_search_repository import RecurringSearchRepository
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError

Conflict = RecurringWorkflowConflictError


class RecurringSearchService:
    def __init__(
        self,
        repository: RecurringSearchRepository,
        browser: SearchBrowser,
        *,
        enabled: Callable[[RecurringSearchGrant], bool] | None = None,
    ):
        self.repository, self.browser = repository, browser
        self.enabled = enabled or (lambda _: True)

    def _require_enabled(self, grant: RecurringSearchGrant) -> None:
        if not self.enabled(grant):
            raise Conflict("Recurring search capability is disabled")

    def _profile(self, grant: RecurringSearchGrant) -> None:
        binding = grant.scope.account.binding
        profiles = self.browser.list_profiles()
        validate_browser_binding(binding, profiles)
        profile = next(
            p
            for p in profiles
            if p.engine == binding.browser_engine and p.profile_name == binding.browser_profile_name
        )
        if set(profile.allowed_origins) != set(binding.allowed_origins):
            raise Conflict("Exact browser origins changed")

    def preview(self, profile_id: UUID, command: RecurringSearchCommand) -> RecurringSearchGrant:
        now = datetime.now(UTC)
        source = self.repository.get(profile_id, command.source_execution_id)
        self.repository.require_current(source)
        if (
            source.state != SearchExecutionState.COMPLETED
            or source.result is None
            or now - source.result.captured_at > timedelta(minutes=5)
            or source.result.captured_at > now
            or source.scope.policy.policy.max_pages != 1
        ):
            raise Conflict("A fresh reviewed single-page account capture is required")
        with self.repository._session_factory() as session:
            candidate = self.repository.candidate_fingerprint(session, profile_id)
        schedule = DailyWorkflowSchedule(
            id=source.scope.policy.policy.id,
            profile_id=profile_id,
            enabled=True,
            time_zone=command.time_zone,
            hour=command.hour,
            minute=command.minute,
            weekdays=command.weekdays,
            max_catch_up_days=0,
            max_jobs_per_run=command.max_results_per_run,
            search_policies=(
                SearchPolicyReference(
                    policy_id=source.scope.policy.policy.id, revision=source.scope.policy.revision
                ),
            ),
        )
        value = RecurringSearchGrant(
            id=uuid4(),
            profile_id=profile_id,
            revision=1,
            state="PREVIEW",
            source_execution_id=source.id,
            scope=source.scope,
            schedule=schedule,
            account_context_fingerprint=source.result.authority_context.account_context_fingerprint,
            candidate_fingerprint=candidate,
            runtime_epoch=self.repository.runtime_epoch,
            review_fingerprint="0" * 64,
            created_at=now,
            review_expires_at=now + timedelta(minutes=5),
            expires_at=command.expires_at,
            max_runs=command.max_runs,
            max_results_per_run=command.max_results_per_run,
        )
        self._profile(value)
        value = value.model_copy(
            update={"review_fingerprint": recurring_search_review_fingerprint(value)}
        )
        return self.repository.create_grant(value)

    def approve(
        self, profile_id: UUID, grant_id: UUID, approval: RecurringSearchApproval
    ) -> RecurringSearchGrant:
        grant = self.repository.get_grant(profile_id, grant_id)
        if (
            grant.revision != approval.expected_revision
            or grant.review_fingerprint != approval.expected_review_fingerprint
        ):
            raise Conflict("Standing search review changed")
        self._require_enabled(grant)
        self._profile(grant)
        return self.repository.change_state(grant, "ACTIVE")

    def control(
        self, profile_id: UUID, grant_id: UUID, command: RecurringSearchControl
    ) -> RecurringSearchGrant:
        grant = self.repository.get_grant(profile_id, grant_id)
        if grant.revision != command.expected_revision:
            raise Conflict("Standing search revision changed")
        return self.repository.change_state(
            grant, "PAUSED" if command.action == "PAUSE" else "REVOKED"
        )

    def _validate(
        self,
        grant: RecurringSearchGrant,
        occurrence: RecurringSearchOccurrence,
        session: BrowserSessionSnapshot,
        now: datetime,
    ) -> None:
        scope, binding, observation = (
            occurrence.scope,
            grant.scope.account.binding,
            session.observation,
        )
        active = [
            s
            for s in self.browser.list_sessions()
            if s.engine == binding.browser_engine
            and s.profile_name == binding.browser_profile_name
            and s.state
            in {
                BrowserSessionState.ACTIVE,
                BrowserSessionState.STARTING,
                BrowserSessionState.USER_TAKEOVER,
            }
        ]
        profiles = [
            p
            for p in self.browser.list_profiles()
            if p.engine == binding.browser_engine and p.profile_name == binding.browser_profile_name
        ]
        if (
            len(active) != 1
            or active[0].id != str(scope.browser_session_id)
            or len(profiles) != 1
            or profiles[0].state != "ACTIVE"
            or set(profiles[0].allowed_origins) != set(binding.allowed_origins)
            or session.id != str(scope.browser_session_id)
            or session.workflow_id != scope.workflow_id
            or session.engine != binding.browser_engine
            or session.profile_name != binding.browser_profile_name
            or set(session.allowed_origins) != set(binding.allowed_origins)
            or session.state != BrowserSessionState.ACTIVE
            or observation is None
            or observation.private_context is not None
            or observation.authority_context is None
            or not observation.authority_context.current_url_fingerprint
            or observation.authority_context.account_context_fingerprint
            != grant.account_context_fingerprint
            or observation.url != scope.policy.policy.saved_search_url
            or session.current_url != observation.url
            or observation.origin != exact_origin(observation.url)
            or observation.modals
            or observation.validation_errors
            or not timedelta(0) <= now - observation.observed_at <= timedelta(minutes=5)
        ):
            raise Conflict("Recurring search account, navigation or browser identity changed")
        # Explicitly qualify the provider page before consuming any listing evidence.
        if BoardAdapter(binding.portal).assess(observation).stage.value != "SEARCH":
            raise Conflict("Recurring search requires user intervention")

    def execute(
        self, grant: RecurringSearchGrant, occurrence: RecurringSearchOccurrence
    ) -> RecurringSearchOccurrence:
        launched = False
        try:
            self._require_enabled(grant)
            self.repository.require_active(grant, datetime.now(UTC))
            self._profile(grant)
            try:
                session = self.browser.create_search_session(occurrence.scope, self.repository)
                launched = True
            except (BrowserPolicyError, BrowserSessionStateError):
                return self.repository.finish(
                    grant, occurrence, state="HELD", reason="SEARCH_LAUNCH_POLICY_HOLD"
                )
            except Exception:
                return self.repository.finish(
                    grant, occurrence, state="UNCERTAIN", reason="SEARCH_LAUNCH_OUTCOME_UNCERTAIN"
                )
            self._validate(grant, occurrence, session, datetime.now(UTC))
            self._require_enabled(grant)
            self.repository.require_active(grant, datetime.now(UTC))
            session = self.browser.observe(session.id)
            self._validate(grant, occurrence, session, datetime.now(UTC))
            observation = session.observation
            assert observation is not None
            page = observe_search_page(
                observation,
                grant.scope.account.binding,
                now=datetime.now(UTC),
                first_page_only=True,
            )
            results = [
                SearchResultListing(
                    evidence=item,
                    assessment=assess_filters(grant.scope.policy.policy.filters, item),
                )
                for item in page.listings[: grant.max_results_per_run]
            ]
            truncated = len(page.listings) > grant.max_results_per_run or any(
                (c.label or c.text).strip().casefold() in {"next", "next page"}
                for c in observation.controls
            )
            self._require_enabled(grant)
            self.repository.require_active(grant, datetime.now(UTC))
            self.browser.stop(session.id)
            launched = False
            return self.repository.finish(
                grant,
                occurrence,
                state="COMPLETED",
                listings=results,
                page_fingerprint=page.page_fingerprint,
                truncated=truncated,
            )
        except Exception:
            return self.repository.finish(
                grant, occurrence, state="HELD", reason="SEARCH_CONTEXT_OR_EVIDENCE_HOLD"
            )
        finally:
            if launched:
                # Cleanup never acts on an unrelated session or releases occurrence admission.
                try:
                    current = self.browser.get_session(str(occurrence.scope.browser_session_id))
                    if current.workflow_id == occurrence.scope.workflow_id:
                        self.browser.stop(current.id)
                except Exception:
                    pass

    def tick(self, now: datetime | None = None) -> list[RecurringSearchOccurrence]:
        now = now or datetime.now(UTC)
        results: list[RecurringSearchOccurrence] = []
        for grant in self.repository.list_grants():
            if grant.state != "ACTIVE":
                continue
            try:
                if grant.runtime_epoch != self.repository.runtime_epoch:
                    self.repository.change_state(grant, "HELD", "PRIOR_RUNTIME_REQUIRES_NEW_REVIEW")
                    continue
                if grant.expires_at <= now:
                    self.repository.change_state(grant, "EXHAUSTED", "STANDING_SEARCH_EXPIRED")
                    continue
                history = self.repository.occurrences(grant.profile_id, grant.id)
                if len(history) >= grant.max_runs:
                    self.repository.change_state(grant, "EXHAUSTED", "RUN_BUDGET_EXHAUSTED")
                    continue
                self._require_enabled(grant)
                self.repository.require_active(grant, now)
                occurrence = self.repository.claim(grant, now)
                if occurrence is not None:
                    result = self.execute(grant, occurrence)
                    results.append(result)
                    if result.state in {"HELD", "UNCERTAIN"}:
                        self.repository.change_state(grant, "HELD", result.hold_reason)
            except Exception:
                # Isolate candidates and preserve every admitted occurrence on failure.
                try:
                    current = self.repository.get_grant(grant.profile_id, grant.id)
                    if current == grant:
                        self.repository.change_state(grant, "HELD", "SEARCH_POLICY_OR_LEDGER_HOLD")
                except Exception:
                    pass
        return results
