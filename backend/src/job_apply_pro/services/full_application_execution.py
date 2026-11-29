"""Dispatch exactly one approved full-form operation through existing execution gates."""

from typing import Protocol

from job_apply_pro.domain.application_routing import (
    FullApplicationAction,
    FullApplicationAssessment,
)
from job_apply_pro.domain.applications import (
    Application,
    ApplicationFieldBindingRecord,
    ApplicationFieldExecution,
    ApplicationFieldExecutionApproval,
)
from job_apply_pro.domain.browser import BrowserActionKind
from job_apply_pro.domain.full_application_execution import (
    FullApplicationStepApproval,
    FullApplicationStepResult,
)
from job_apply_pro.domain.greenhouse_application import GreenhouseApplicationLaunchPreview
from job_apply_pro.domain.greenhouse_form import GreenhouseFormActionApproval
from job_apply_pro.domain.portals import (
    PortalKind,
    SupervisedPortalLinkNavigationReview,
    SupervisedPortalRunSnapshot,
    SupervisedPortalRunState,
)
from job_apply_pro.services.supervised_portals import (
    SupervisedPortalPolicyError,
    SupervisedPortalStateError,
)


class FullFormReviewProtocol(Protocol):
    def get(self, run_id: str) -> SupervisedPortalRunSnapshot: ...

    def review_full_application_form(
        self, run_id: str, review: SupervisedPortalLinkNavigationReview
    ) -> FullApplicationAssessment: ...


class FieldExecutorProtocol(Protocol):
    def execute(
        self, run_id: str, approval: ApplicationFieldExecutionApproval
    ) -> ApplicationFieldExecution: ...

    def list_for_application(self, application_id: str) -> list[ApplicationFieldExecution]: ...


class GreenhouseExecutorProtocol(Protocol):
    def preview(self, application_id: str) -> GreenhouseApplicationLaunchPreview: ...

    def execute_form_action(
        self, approval: GreenhouseFormActionApproval
    ) -> SupervisedPortalRunSnapshot: ...


class EmployerExecutorProtocol(Protocol):
    def execute(self, approval: FullApplicationStepApproval) -> FullApplicationStepResult: ...


class BindingRepositoryProtocol(Protocol):
    def get(self, binding_id: str) -> ApplicationFieldBindingRecord | None: ...


class ApplicationRepositoryProtocol(Protocol):
    def get(self, application_id: str) -> Application | None: ...


class FullApplicationExecutionService:
    """No fabricated answers, generated approvals, unbound uploads or final submissions."""

    def __init__(
        self,
        *,
        supervised: FullFormReviewProtocol,
        fields: FieldExecutorProtocol,
        greenhouse: GreenhouseExecutorProtocol,
        bindings: BindingRepositoryProtocol,
        applications: ApplicationRepositoryProtocol,
        employer: EmployerExecutorProtocol | None = None,
    ) -> None:
        self._supervised = supervised
        self._fields = fields
        self._greenhouse = greenhouse
        self._bindings = bindings
        self._applications = applications
        self._employer = employer

    def execute(self, approval: FullApplicationStepApproval) -> FullApplicationStepResult:
        application = self._applications.get(approval.application_id)
        run = self._supervised.get(approval.run_id)
        if application is None or application.workflow_id != run.workflow_id:
            raise SupervisedPortalStateError(
                "Full-form step does not match this application workflow"
            )
        plan = self._supervised.review_full_application_form(
            approval.run_id,
            SupervisedPortalLinkNavigationReview(
                expected_page_fingerprint=approval.review_page_fingerprint
            ),
        )
        if (
            not plan.supported
            or plan.review_fingerprint != approval.plan_review_fingerprint
            or plan.page_fingerprint != approval.review_page_fingerprint
            or plan.portal is not run.portal
        ):
            raise SupervisedPortalStateError("Full-form plan changed; capture and review it again")
        candidates = [
            control for control in plan.controls if control.control_key == approval.control_key
        ]
        if len(candidates) != 1 or candidates[0].action.value != approval.action:
            raise SupervisedPortalPolicyError(
                "The exact form control does not support this reviewed step"
            )
        if (
            approval.action == FullApplicationAction.REVIEW_NAVIGATION.value
            and not plan.ready_to_advance
        ):
            raise SupervisedPortalPolicyError(
                "Unresolved fields or legal controls block form advancement"
            )
        if approval.employer_approval is not None:
            if self._employer is None:
                raise SupervisedPortalPolicyError("Native employer execution is unavailable")
            return self._employer.execute(approval)
        if run.portal is PortalKind.GREENHOUSE:
            # Recheck the current source, candidate, qualification and immutable-document chain.
            launch = self._greenhouse.preview(approval.application_id)
            if launch.workflow_id != run.workflow_id:
                raise SupervisedPortalStateError("Greenhouse readiness belongs to another workflow")
        if approval.action == FullApplicationAction.REVIEW_FIELD.value:
            field_approval = approval.field_approval
            if field_approval is None:
                raise SupervisedPortalPolicyError("An exact field approval is required")
            binding = self._bindings.get(field_approval.binding_id)
            if (
                binding is None
                or binding.application_id != approval.application_id
                or binding.control_key != approval.control_key
                or binding.portal != run.portal.value
                or binding.page_fingerprint != plan.page_fingerprint
                or field_approval.review_page_fingerprint != plan.page_fingerprint
            ):
                raise SupervisedPortalStateError(
                    "Approved binding does not match this exact form step"
                )
            if run.portal is PortalKind.GREENHOUSE and (
                plan.greenhouse_form is None
                or field_approval.greenhouse_form_review_fingerprint
                != plan.greenhouse_form.review_fingerprint
            ):
                raise SupervisedPortalStateError(
                    "Greenhouse field approval belongs to another form review"
                )
            prior_executions = self._fields.list_for_application(application.id)
            if any(
                (item.binding_id == binding.id or item.control_key == approval.control_key)
                and item.supervised_run_id == run.id
                and item.page_fingerprint_before == plan.page_fingerprint
                for item in prior_executions
            ):
                raise SupervisedPortalStateError(
                    "This field was already attempted; capture and reconcile before retrying"
                )
            result = self._fields.execute(run.id, field_approval)
            return FullApplicationStepResult(
                application_id=application.id,
                run_id=run.id,
                control_key=approval.control_key,
                action=approval.action,
                field_execution=result,
                operation_verified=(
                    result.verified
                    and result.error is None
                    and result.id not in {item.id for item in prior_executions}
                    and result.application_id == application.id
                    and result.binding_id == binding.id
                    and result.supervised_run_id == run.id
                    and result.browser_session_id == run.browser_session_id
                    and result.portal == run.portal.value
                    and result.control_key == approval.control_key
                    and result.page_fingerprint_before == approval.review_page_fingerprint
                ),
            )
        if run.portal is not PortalKind.GREENHOUSE:
            raise SupervisedPortalPolicyError(
                "Upload/navigation execution is available only through reviewed Greenhouse actions"
            )
        form_approval = approval.greenhouse_approval
        if (
            form_approval is None
            or form_approval.application_id != application.id
            or form_approval.run_id != run.id
            or form_approval.control_key != approval.control_key
            or form_approval.action.value != approval.action
            or plan.greenhouse_form is None
            or form_approval.form_review_fingerprint != plan.greenhouse_form.review_fingerprint
        ):
            raise SupervisedPortalStateError(
                "Greenhouse action approval does not match this exact form step"
            )
        before = self._supervised.get(run.id)
        if (
            before.browser_session_id != run.browser_session_id
            or before.workflow_id != run.workflow_id
            or before.portal is not run.portal
            or before.page_fingerprint != approval.review_page_fingerprint
            or before.allowed_origins != run.allowed_origins
        ):
            raise SupervisedPortalStateError("The application changed before the approved step")
        updated = self._greenhouse.execute_form_action(form_approval)
        return FullApplicationStepResult(
            application_id=application.id,
            run_id=run.id,
            control_key=approval.control_key,
            action=approval.action,
            run=updated,
            operation_verified=self._verified_greenhouse_operation(
                before, updated, approval.action
            ),
        )

    @staticmethod
    def _verified_greenhouse_operation(
        before: SupervisedPortalRunSnapshot, after: SupervisedPortalRunSnapshot, action: str
    ) -> bool:
        """Require this call's one new exact evidence item, never an older success signal."""
        if (
            after.id != before.id
            or after.browser_session_id != before.browser_session_id
            or after.workflow_id != before.workflow_id
            or after.portal is not before.portal
            or after.allowed_origins != before.allowed_origins
            or after.state
            in {
                SupervisedPortalRunState.STOPPED,
                SupervisedPortalRunState.SUBMISSION_UNCERTAIN,
                SupervisedPortalRunState.SUBMISSION_CONFIRMED,
            }
        ):
            return False
        prior = {item.id: item for item in before.evidence}
        if len(prior) != len(before.evidence) or len(after.evidence) != len(prior) + 1:
            return False
        preserved = {item.id: item for item in after.evidence if item.id in prior}
        if preserved != prior:
            return False
        new = [item for item in after.evidence if item.id not in prior]
        if len(new) != 1:
            return False
        evidence = new[0]
        expected_action = (
            BrowserActionKind.UPLOAD
            if action == "REVIEW_DOCUMENT_UPLOAD"
            else BrowserActionKind.CLICK
        )
        return (
            evidence.verified
            and evidence.run_id == before.id
            and evidence.sequence == max((item.sequence for item in before.evidence), default=0) + 1
            and evidence.action_kind is expected_action
            and evidence.before_fingerprint == before.page_fingerprint
            and evidence.after_fingerprint == after.page_fingerprint
            and evidence.action_fingerprint
            not in {item.action_fingerprint for item in before.evidence}
        )
