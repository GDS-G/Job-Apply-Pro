"""Bounded application loop over reviewed facts and durable single-use effects.

No provider is enabled by this module. A production driver must independently
revalidate native controls and return exact operation evidence, not a run state.
"""

from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
from typing import Literal, Protocol, runtime_checkable

from pydantic import Field, model_validator

from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorityContext,
    ApplicationAuthorization,
    ApplicationStepPlan,
    ApplicationStepReceipt,
    AuthorityModel,
    AuthorizedApplicationAction,
    authority_fingerprint,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.storage.application_authorization_repository import (
    ApplicationAuthorizationConflictError,
    ApplicationAuthorizationRepository,
)


class ApplicationCapture(AuthorityModel):
    context: ApplicationAuthorityContext
    plan: ApplicationStepPlan | None = None
    hold: (
        Literal[
            "UNKNOWN_QUESTION",
            "LOGIN",
            "CHALLENGE",
            "LEGAL_REVIEW",
            "UNSUPPORTED_CONTROL",
            "FINAL_REVIEW",
            "NOT_READY",
        ]
        | None
    ) = None

    @model_validator(mode="after")
    def one_disposition(self) -> "ApplicationCapture":
        if (self.plan is None) == (self.hold is None):
            raise ValueError("Capture must expose one exact plan or an explicit hold")
        return self


class ApplicationEffectEvidence(AuthorityModel):
    receipt_id: str
    application_id: str
    run_id: str
    browser_session_id: str
    operation_key: str = Field(pattern=r"^[a-f0-9]{64}$")
    page_fingerprint_before: str = Field(pattern=r"^[a-f0-9]{32}$")
    page_fingerprint_after: str = Field(pattern=r"^[a-f0-9]{32}$")
    execution_id: str = Field(min_length=1, max_length=100)
    action_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    verified: bool
    error: str | None = None


class ApplicationRunReport(AuthorityModel):
    authorization_id: str
    verified_steps: int
    status: Literal["REVIEW_REQUIRED", "BLOCKED", "UNCERTAIN", "BUDGET_REACHED"]
    reason: str
    last_receipt_id: str | None = None
    submitted: Literal[False] = False


class ApplicationExecutionDriver(Protocol):
    def capture(self, grant: ApplicationAuthorization) -> ApplicationCapture: ...
    def perform(
        self, grant: ApplicationAuthorization, receipt: ApplicationStepReceipt
    ) -> ApplicationEffectEvidence: ...


@runtime_checkable
class ApplicationNavigationDriver(Protocol):
    def continue_navigation(
        self,
        grant: ApplicationAuthorization,
        receipt: ApplicationStepReceipt,
        evidence: ApplicationEffectEvidence,
    ) -> ApplicationAuthorization: ...


class ApplicationCoordinator:
    def __init__(
        self,
        repository: ApplicationAuthorizationRepository,
        driver: ApplicationExecutionDriver,
        *,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._repository, self._driver, self._clock = repository, driver, clock

    def run(self, grant_id: str, expected_revision: int) -> ApplicationRunReport:
        completed = 0
        last: str | None = None
        grant = self._repository.get(grant_id)
        if grant.revision != expected_revision or grant.status != "ACTIVE":
            return ApplicationRunReport(
                authorization_id=grant_id,
                verified_steps=0,
                status="BLOCKED",
                reason="AUTHORITY_CHANGED",
            )
        for _ in range(grant.request.max_steps):
            try:
                current = self._driver.capture(grant)
                if current.context.fingerprint != grant.effective_context.fingerprint:
                    raise ApplicationAuthorizationConflictError("Authority context changed")
                if current.hold:
                    return ApplicationRunReport(
                        authorization_id=grant_id,
                        verified_steps=completed,
                        status="REVIEW_REQUIRED",
                        reason=current.hold,
                        last_receipt_id=last,
                    )
                assert current.plan is not None
                admitted = self._repository.admit(
                    grant_id, grant.revision, current.context, current.plan, self._clock()
                )
                last = admitted.id
                # Capture again immediately before admission is consumed. If this
                # fails, leave the journal held rather than inferring no effect.
                fresh = self._driver.capture(grant)
                if fresh.hold or fresh.plan != admitted.plan or fresh.context != current.context:
                    raise ApplicationAuthorizationConflictError(
                        "Application changed before dispatch"
                    )
                claimed = self._repository.claim(admitted.id, fresh.context, self._clock())
            except Exception:
                return ApplicationRunReport(
                    authorization_id=grant_id,
                    verified_steps=completed,
                    status="BLOCKED",
                    reason="CONTEXT_OR_ADMISSION_CHANGED",
                    last_receipt_id=last,
                )
            try:
                evidence = self._driver.perform(grant, claimed)
                if not self._exact_evidence(grant, claimed, evidence):
                    self._repository.finish(claimed.id, "UNCERTAIN", self._clock())
                    return ApplicationRunReport(
                        authorization_id=grant_id,
                        verified_steps=completed,
                        status="UNCERTAIN",
                        reason="EXACT_EFFECT_UNVERIFIED",
                        last_receipt_id=last,
                    )
                verified = self._repository.finish(
                    claimed.id,
                    "VERIFIED",
                    self._clock(),
                    authority_fingerprint(evidence.model_dump(mode="json")),
                )
            except Exception:
                # The call may have reached the site even if no result returned.
                # Never restart it or assume failure means that nothing happened.
                # DISPATCHING itself remains a durable replay barrier if persistence fails.
                with suppress(Exception):
                    self._repository.finish(claimed.id, "UNCERTAIN", self._clock())
                return ApplicationRunReport(
                    authorization_id=grant_id,
                    verified_steps=completed,
                    status="UNCERTAIN",
                    reason="EFFECT_OUTCOME_UNCERTAIN",
                    last_receipt_id=last,
                )
            completed += 1
            if claimed.plan.action is AuthorizedApplicationAction.NAVIGATE:
                try:
                    if not isinstance(self._driver, ApplicationNavigationDriver):
                        raise ApplicationAuthorizationConflictError(
                            "Native continuation is unavailable"
                        )
                    updated = self._driver.continue_navigation(grant, verified, evidence)
                    stored = self._repository.get(grant_id)
                    if (
                        stored != updated
                        or updated.status != "ACTIVE"
                        or updated.revision != grant.revision + 1
                        or (updated.context, updated.request, updated.issued_at)
                        != (grant.context, grant.request, grant.issued_at)
                        or updated.continuations[:-1] != grant.continuations
                        or updated.continuations[-1].receipt_id != verified.id
                    ):
                        raise ApplicationAuthorizationConflictError("Derived authority changed")
                    grant = updated
                except Exception:
                    return ApplicationRunReport(
                        authorization_id=grant_id,
                        verified_steps=completed,
                        status="BLOCKED",
                        reason="NAVIGATION_CONTINUATION_UNPROVEN",
                        last_receipt_id=last,
                    )
        return ApplicationRunReport(
            authorization_id=grant_id,
            verified_steps=completed,
            status="BUDGET_REACHED",
            reason="STEP_BUDGET_REACHED",
            last_receipt_id=last,
        )

    @staticmethod
    def _exact_evidence(
        grant: ApplicationAuthorization,
        receipt: ApplicationStepReceipt,
        evidence: ApplicationEffectEvidence,
    ) -> bool:
        context = grant.effective_context
        return (
            evidence.verified
            and evidence.error is None
            and (
                evidence.receipt_id,
                evidence.application_id,
                evidence.run_id,
                evidence.browser_session_id,
                evidence.operation_key,
                evidence.page_fingerprint_before,
            )
            == (
                receipt.id,
                context.application_id,
                context.run_id,
                context.browser_session_id,
                receipt.plan.operation_key,
                receipt.plan.page_fingerprint,
            )
        )
