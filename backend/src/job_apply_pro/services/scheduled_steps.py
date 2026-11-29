"""One due, explicitly granted non-final step through the real execution gates."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from job_apply_pro.domain.application_routing import FullApplicationAction
from job_apply_pro.domain.full_application_execution import (
    FullApplicationStepApproval,
    FullApplicationStepResult,
)
from job_apply_pro.domain.portals import (
    PortalInterventionReason,
    SupervisedPortalLinkNavigationReview,
    SupervisedPortalRunState,
)
from job_apply_pro.domain.scheduled_steps import (
    ScheduledStepCommand,
    ScheduledStepContext,
    ScheduledStepGrant,
    ScheduledStepGrantRequest,
    ScheduledStepReport,
)
from job_apply_pro.services.full_application_execution import FullFormReviewProtocol
from job_apply_pro.services.recurring_configuration import RecurringConfigurationService
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.scheduled_step_repository import ScheduledStepRepository


class ScheduledStepPreflightError(RecurringWorkflowConflictError):
    def __init__(self, message: str, reason: str = "STALE_CONTEXT") -> None:
        super().__init__(message)
        self.reason = reason


class ExactStepExecutor(Protocol):
    def execute(self, approval: FullApplicationStepApproval) -> FullApplicationStepResult: ...


class ScheduledStepService:
    def __init__(
        self,
        repository: ScheduledStepRepository,
        supervised: FullFormReviewProtocol,
        executor: ExactStepExecutor,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.repository = repository
        self.supervised = supervised
        self.executor = executor
        self.clock = clock

    def context(self, application_id: str) -> ScheduledStepContext:
        profile_id, fingerprint = self.repository.context_scope(application_id)
        return ScheduledStepContext(
            profile_id=profile_id,
            source_review_fingerprint=fingerprint,
            configuration=RecurringConfigurationService(self.repository).get(profile_id),
        )

    def _preflight(self, approval: FullApplicationStepApproval) -> None:
        run = self.supervised.get(approval.run_id)
        if run.state != SupervisedPortalRunState.AWAITING_USER or any(
            reason != PortalInterventionReason.USER_TAKEOVER for reason in run.intervention_reasons
        ):
            raise ScheduledStepPreflightError(
                "Login, challenge, legal or uncertain state requires intervention",
                "INTERVENTION_REQUIRED",
            )
        plan = self.supervised.review_full_application_form(
            approval.run_id,
            SupervisedPortalLinkNavigationReview(
                expected_page_fingerprint=approval.review_page_fingerprint
            ),
        )
        if (
            not plan.supported
            or plan.page_fingerprint != approval.review_page_fingerprint
            or plan.review_fingerprint != approval.plan_review_fingerprint
            or plan.portal != run.portal
        ):
            raise ScheduledStepPreflightError("Exact reviewed form changed or is unknown")
        if any(
            control.action == FullApplicationAction.USER_INTERVENTION for control in plan.controls
        ):
            raise ScheduledStepPreflightError(
                "Legal or intervention controls require the user", "INTERVENTION_REQUIRED"
            )
        matches = [
            control
            for control in plan.controls
            if control.control_key == approval.control_key
            and control.action.value == approval.action
        ]
        if len(matches) != 1:
            raise ScheduledStepPreflightError("Exact non-final step is not available")
        if approval.action == "REVIEW_NAVIGATION" and not plan.ready_to_advance:
            raise ScheduledStepPreflightError("Unresolved form requirements block navigation")

    def issue(
        self, profile_id: UUID, request: ScheduledStepGrantRequest, now: datetime | None = None
    ) -> ScheduledStepGrant:
        if profile_id != request.profile_id:
            raise ValueError("Grant candidate does not match route")
        self._preflight(request.approval)
        return self.repository.issue(request, now or datetime.now(UTC))

    def run_due(
        self,
        profile_id: UUID,
        command: ScheduledStepCommand,
        now: datetime | None = None,
        *,
        admission_gate: Callable[
            [Callable[[], tuple[ScheduledStepGrant, str, ScheduledStepReport]]],
            tuple[ScheduledStepGrant, str, ScheduledStepReport],
        ]
        | None = None,
        on_finished: Callable[[], None] | None = None,
    ) -> ScheduledStepReport:
        grant = self.repository.get_grant(profile_id, command.grant_id)
        self._preflight(grant.request.approval)

        def admit() -> tuple[ScheduledStepGrant, str, ScheduledStepReport]:
            return self.repository.admit(
                profile_id, command.grant_id, command.expected_revision, now or self.clock()
            )

        grant, owner, admitted = admission_gate(admit) if admission_gate else admit()
        try:
            return self._execute_admitted(profile_id, grant, owner, admitted)
        finally:
            if on_finished is not None:
                on_finished()

    def _execute_admitted(
        self, profile_id: UUID, grant: ScheduledStepGrant, owner: str, admitted: ScheduledStepReport
    ) -> ScheduledStepReport:
        # Admission is the linearization point. Revocation blocks later admission;
        # it cannot retract a step already handed to the existing effect ledger.
        state: str = "UNCERTAIN"
        try:
            self._preflight(grant.request.approval)
        except Exception:
            report = admitted.model_copy(update={"status": "BLOCKED"})
            self.repository.complete(profile_id, owner, report)
            return report
        try:
            result = self.executor.execute(grant.request.approval)
            if (result.application_id, result.run_id, result.control_key, result.action) != (
                grant.request.approval.application_id,
                grant.request.approval.run_id,
                grant.request.approval.control_key,
                grant.request.approval.action,
            ):
                raise ValueError("Executor result scope changed")
            if result.operation_verified:
                state = "VERIFIED_CAPTURE_REQUIRED"
            # The common executor verifies this exact new native operation, not
            # an old page state or earlier evidence. False remains consumed.
        except Exception:
            state = "UNCERTAIN"
        report = ScheduledStepReport.model_validate({**admitted.model_dump(), "status": state})
        self.repository.complete(profile_id, owner, report)
        return report
