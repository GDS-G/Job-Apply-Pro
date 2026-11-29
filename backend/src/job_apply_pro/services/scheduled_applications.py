"""Execute one scheduled invocation through the existing bounded application coordinator."""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorization,
    ApplicationStepReceipt,
)
from job_apply_pro.domain.scheduled_applications import (
    ScheduledApplicationApproval,
    ScheduledApplicationGrant,
    ScheduledApplicationPreview,
    ScheduledApplicationPreviewRequest,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.application_authority import ApplicationAuthorityService
from job_apply_pro.services.application_coordinator import (
    ApplicationCapture,
    ApplicationCoordinator,
    ApplicationEffectEvidence,
    ApplicationExecutionDriver,
    ApplicationNavigationDriver,
    ApplicationRunReport,
)
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.scheduled_application_repository import ScheduledApplicationRepository


class ScheduledApplicationDriver:
    """Cancellation fences each next capture/effect without inventing operation authority."""

    def __init__(self, driver: ApplicationExecutionDriver, check: Callable[[], None]) -> None:
        self.driver, self.check = driver, check

    def capture(self, grant: ApplicationAuthorization) -> ApplicationCapture:
        self.check()
        return self.driver.capture(grant)

    def perform(
        self, grant: ApplicationAuthorization, receipt: ApplicationStepReceipt
    ) -> ApplicationEffectEvidence:
        self.check()
        return self.driver.perform(grant, receipt)

    def continue_navigation(
        self,
        grant: ApplicationAuthorization,
        receipt: ApplicationStepReceipt,
        evidence: ApplicationEffectEvidence,
    ) -> ApplicationAuthorization:
        self.check()
        if not isinstance(self.driver, ApplicationNavigationDriver):
            raise RecurringWorkflowConflictError("Verified native continuation is unavailable")
        return self.driver.continue_navigation(grant, receipt, evidence)


class ScheduledApplicationService:
    def __init__(
        self,
        repository: ScheduledApplicationRepository,
        authority: ApplicationAuthorityService,
        driver: ApplicationExecutionDriver,
        *,
        clock: Callable[[], datetime] = utc_now,
        enabled: Callable[[], bool] = lambda: True,
    ) -> None:
        self.repository, self.authority, self.driver = repository, authority, driver
        self.clock, self.enabled = clock, enabled

    def preview(
        self, profile_id: UUID, application_id: str, request: ScheduledApplicationPreviewRequest
    ) -> ScheduledApplicationPreview:
        if not self.enabled():
            raise RecurringWorkflowConflictError("Scheduled application execution is unavailable")
        preview = self.repository.preview(profile_id, application_id, request, self.clock())
        context = self.authority.refresh(preview.authorization)
        if context != preview.authorization.effective_context:
            raise RecurringWorkflowConflictError(
                "Existing application authority needs fresh review"
            )
        # Browser capture can change pins; read and compare the durable snapshot again.
        if self.repository.preview(profile_id, application_id, request, self.clock()) != preview:
            raise RecurringWorkflowConflictError("Scheduled review changed while capturing")
        return preview

    def approve(
        self, profile_id: UUID, application_id: str, request: ScheduledApplicationApproval
    ) -> ScheduledApplicationGrant:
        preview = self.preview(
            profile_id,
            application_id,
            ScheduledApplicationPreviewRequest.model_validate(
                request.model_dump(exclude={"expected_review_fingerprint", "confirmation_phrase"})
            ),
        )
        if preview.fingerprint != request.expected_review_fingerprint:
            raise RecurringWorkflowConflictError("Exact scheduled application review changed")
        return self.repository.issue(preview, self.clock())

    def run_due(self, grant: ScheduledApplicationGrant) -> ScheduledApplicationGrant:
        if not self.enabled():
            raise RecurringWorkflowConflictError("Scheduled application execution is unavailable")
        # Commit occurrence, daily budget, canonical identity and one-use grant before
        # even the first browser capture. Unknown construction/effect outcomes stay consumed.
        admitted, owner = self.repository.admit(grant, self.clock())

        def check() -> None:
            if not self.enabled():
                raise RecurringWorkflowConflictError("Scheduled application execution was disabled")
            self.repository.require_running(admitted, owner, self.clock())

        try:
            result = ApplicationCoordinator(
                self.repository.authorities,
                ScheduledApplicationDriver(self.driver, check),
                clock=self.clock,
            ).run(admitted.preview.authorization.id, admitted.preview.authorization.revision)
        except Exception:
            result = ApplicationRunReport(
                authorization_id=admitted.preview.authorization.id,
                verified_steps=0,
                status="UNCERTAIN",
                reason="SCHEDULED_RUN_OUTCOME_UNCERTAIN",
            )
        return self.repository.complete(admitted, owner, result, self.clock())
