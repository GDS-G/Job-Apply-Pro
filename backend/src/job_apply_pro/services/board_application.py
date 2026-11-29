"""Source-derived application-owned board browser and one exact non-final launch."""

from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from pydantic import AnyHttpUrl

from job_apply_pro.browser.native_board_launch import build_launch_action, launch_control
from job_apply_pro.browser.operation_permits import RuntimeOperationScope, action_fingerprint
from job_apply_pro.domain.board_adapters import BoardDisposition, BoardStage
from job_apply_pro.domain.board_application import BoardApplicationApproval, BoardApplicationPreview
from job_apply_pro.domain.board_discovery import BoardSavedJobReview
from job_apply_pro.domain.browser import BrowserAction, BrowserSessionSnapshot, BrowserSessionState
from job_apply_pro.domain.external_effects import ExternalEffectKind, ExternalEffectStatus
from job_apply_pro.domain.job_discovery import LinkedInSavedJobReview
from job_apply_pro.domain.portals import (
    PortalKind,
    SupervisedPortalRunCreate,
    SupervisedPortalRunSnapshot,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.portals.board_adapters import BoardAdapter
from job_apply_pro.services.browser_runtime import BrowserRuntimeService
from job_apply_pro.services.employer_handoff import EmployerHandoffService, ReadinessProtocol
from job_apply_pro.services.external_effects import ExternalEffectService
from job_apply_pro.services.job_readiness import fingerprint
from job_apply_pro.services.supervised_portals import SupervisedPortalService


class BoardApplicationService:
    def __init__(
        self,
        readiness: ReadinessProtocol,
        source: EmployerHandoffService,
        browser: BrowserRuntimeService,
        supervised: SupervisedPortalService,
        effects: ExternalEffectService,
    ) -> None:
        self.readiness, self.source = readiness, source
        self.browser, self.supervised, self.effects = browser, supervised, effects

    def preview(
        self, application_id: str, *, observed: BrowserSessionSnapshot | None = None
    ) -> BoardApplicationPreview:
        current = self.readiness.snapshot(application_id)
        source = current.source
        if not isinstance(source, (BoardSavedJobReview, LinkedInSavedJobReview)):
            raise ValueError("An exact saved supported board posting is required")
        context = self.source.source_context(application_id, source.capture.run_id)
        portal = (
            PortalKind.LINKEDIN if isinstance(source, LinkedInSavedJobReview) else source.portal
        )
        self.supervised.require_saved_board_launch(portal)
        if self.effects.has_unresolved_subject("board_launch", application_id):
            raise ValueError("A prior browser opening is unresolved; inspect the existing run")
        captured = self.browser.get_session(context.source_session_id)
        runs = [r for r in self.supervised.list_runs() if r.workflow_id == current.workflow_id]
        sessions = self.browser.list_sessions(current.workflow_id)
        if len(runs) > 1 or len(sessions) > 1 or (bool(runs) != bool(sessions)):
            raise ValueError("An existing or interrupted application browser must be inspected")
        run = runs[0] if runs else self.supervised.get(context.source_run_id)
        phase = "START" if runs else "OPEN"
        session = observed or self.browser.observe(run.browser_session_id)
        observation = session.observation
        if (
            session.id != run.browser_session_id
            or observation is None
            or session.workflow_id != run.workflow_id
            or session.state not in {BrowserSessionState.ACTIVE, BrowserSessionState.USER_TAKEOVER}
            or run.state.value not in {"AWAITING_USER", "INTERVENTION_REQUIRED"}
            or session.profile_name != captured.profile_name
            or session.engine != captured.engine
            or session.allowed_origins != captured.allowed_origins
            or session.allowed_origins != [observation.origin]
            or run.allowed_origins != session.allowed_origins
            or run.page_fingerprint != observation.page_fingerprint
            or self.effects.has_unresolved_subject("browser_session", session.id)
            or observation.private_context is not None
            or observation.modals
            or observation.authority_context is None
            or observation.authority_context.current_url_fingerprint is None
            or utc_now() - observation.observed_at > timedelta(minutes=2)
            or observation.observed_at > utc_now() + timedelta(seconds=5)
        ):
            raise ValueError("Fresh exact existing account and owned browser evidence is required")
        if phase == "OPEN" and (
            run.id != source.capture.run_id
            or run.page_fingerprint != source.capture.page_fingerprint
        ):
            raise ValueError("The original saved capture changed")
        job = BoardAdapter(portal).identify_job(source.source_url)
        assessment = BoardAdapter(portal).assess(observation, expected_job=job)
        key = label = None
        if (
            phase == "START"
            and assessment.job == job
            and assessment.stage
            in {BoardStage.APPLICATION, BoardStage.DOCUMENTS, BoardStage.QUESTIONS}
            and assessment.disposition is BoardDisposition.PLAN_AVAILABLE
        ):
            phase = "READY"
        else:
            key = launch_control(observation, job)
            # Reuse the source's actual provider normalizer, never job title inference.
            fresh = self.supervised.review_employer_source(run.id)
            expected = {
                k: getattr(source, k)
                for k in (
                    "external_id",
                    "title",
                    "employer",
                    "location",
                    "description",
                    "source_url",
                )
            }
            if fresh != expected:
                raise ValueError(
                    "Saved posting content changed; import and review current evidence"
                )
            latest = self.browser.get_session(session.id)
            if latest.observation is None or (
                latest.observation.page_fingerprint != observation.page_fingerprint
                or latest.observation.authority_context != observation.authority_context
            ):
                raise ValueError("Source or browser account changed during review")
            label = next(c.label or c.text for c in observation.controls if c.control_key == key)
        payload = dict(
            policy_version="saved-board-launch/1",
            phase=phase,
            context=context.model_dump(mode="json"),
            job=job.model_dump(mode="json"),
            title=source.title,
            employer=source.employer,
            run_id=run.id,
            browser_session_id=session.id,
            profile_name=session.profile_name,
            engine=session.engine.value,
            origin=observation.origin,
            page_fingerprint=observation.page_fingerprint,
            browser_authority=observation.authority_context.model_dump(mode="json"),
            control_key=key,
            control_label=label,
        )
        return BoardApplicationPreview.model_validate(
            payload | {"review_fingerprint": fingerprint(payload)}
        )

    def execute(
        self, application_id: str, approval: BoardApplicationApproval
    ) -> SupervisedPortalRunSnapshot:
        if approval.confirmation_phrase != "OPEN REVIEWED SAVED BOARD APPLICATION":
            raise ValueError("Native saved-board confirmation is required")
        current = self.preview(application_id)
        if current.review_fingerprint != approval.expected_review_fingerprint:
            raise ValueError("Saved source, readiness, account or launch control changed")
        if current.phase == "READY":
            return self.supervised.get(current.run_id)
        if current.phase == "OPEN":
            return self._open(current)
        session = self.browser.resume(current.browser_session_id)
        try:
            fresh = self.preview(application_id, observed=session)
            if fresh != current or session.observation is None:
                raise ValueError("The exact approved launch changed before dispatch")
            action = build_launch_action(session.observation, current.job)
            authority = _LaunchAuthority(self, current, action)
            permit = self.browser.prepare_operation(session.id, action, authority)
            result = self.browser.execute_permitted_action(session.id, action, permit)
            receipt = self.browser.consume_confirmed_operation(result)
            if receipt.authority != authority.scope:
                raise ValueError("Exact launch receipt is unavailable")
            return self.supervised.finish_reviewed_board_launch(current.run_id, result)
        finally:
            self.browser.takeover(current.browser_session_id)

    def _open(self, current: BoardApplicationPreview) -> SupervisedPortalRunSnapshot:
        application_id = current.context.application_id
        # One lifetime claim for this application, independent of changing previews.
        # It commits before stopping the source. Crash/lost response never reopens.
        admission = self.effects.admit(
            effect_key=f"saved-board-open:{application_id}",
            kind=ExternalEffectKind.BROWSER_ACTION,
            subject_type="board_launch",
            subject_id=application_id,
            actor="desktop-user",
            request=current.model_dump(mode="json"),
            policy_version="saved-board-launch-v1",
        )
        self.effects.require_fresh(admission)
        operation = admission.operation.id
        attempt = self.effects.prepare_attempt(
            operation,
            provider="local-browser",
            target_code="saved-board-open",
            request=current.model_dump(mode="json"),
        )
        self.effects.begin_dispatch(operation, attempt.id)
        run = None
        try:
            self.supervised.stop(current.run_id)
            run = self.supervised.start_reviewed_board(
                SupervisedPortalRunCreate(
                    workflow_id=current.context.workflow_id,
                    portal=current.job.portal,
                    start_url=AnyHttpUrl(current.job.canonical_url),
                    profile_name=current.profile_name,
                    engine=current.engine,
                    allowed_origins=[],
                ),
                current.review_fingerprint,
            )
            observed = self.browser.observe(run.browser_session_id)
            after = observed.observation
            if (
                after is None
                or after.authority_context is None
                or after.authority_context.account_context_fingerprint
                != current.browser_authority.account_context_fingerprint
                or after.origin != current.origin
                or observed.workflow_id != current.context.workflow_id
                or observed.profile_name != current.profile_name
                or observed.engine != current.engine
                or observed.allowed_origins != [current.origin]
            ):
                raise ValueError(
                    "Existing account changed while opening the owned application browser"
                )
            launch_control(after, current.job)
            source = self.readiness.snapshot(application_id).source
            if (
                source is None
                or self.source.source_context(application_id, current.context.source_run_id)
                != current.context
            ):
                raise ValueError("Readiness or source changed while opening the application")
            expected = {
                k: getattr(source, k)
                for k in (
                    "external_id",
                    "title",
                    "employer",
                    "location",
                    "description",
                    "source_url",
                )
            }
            if self.supervised.review_employer_source(run.id) != expected:
                raise ValueError("Opened posting differs from the reviewed saved source")
            final = self.browser.get_session(run.browser_session_id)
            if (
                final.observation is None
                or final.observation.authority_context != after.authority_context
                or final.observation.page_fingerprint != after.page_fingerprint
            ):
                raise ValueError("Account or posting changed after reopening review")
            self.effects.finish(
                operation,
                attempt.id,
                status=ExternalEffectStatus.CONFIRMED,
                result_reference=f"board-run:{run.id}",
                result=run.model_dump(mode="json"),
            )
            return self.supervised.get(run.id)
        except Exception:
            if run is not None:
                self.supervised.stop(run.id)
            self.effects.finish(
                operation,
                attempt.id,
                status=ExternalEffectStatus.UNCERTAIN,
                error_code="BOARD_OPEN_UNCONFIRMED",
            )
            raise


class _LaunchAuthority:
    def __init__(
        self,
        service: BoardApplicationService,
        preview: BoardApplicationPreview,
        action: BrowserAction,
    ) -> None:
        self.service, self.preview, self.action = service, preview, action
        self.scope = RuntimeOperationScope(
            operation_id=str(uuid5(NAMESPACE_URL, "board-start:" + preview.context.application_id)),
            application_id=preview.context.application_id,
            run_id=preview.run_id,
            control_key=preview.control_key or "",
            source_authority_fingerprint=preview.review_fingerprint,
            purpose="APPLICATION_STARTED",
        )

    def validate_runtime_operation(
        self, session: BrowserSessionSnapshot, action: BrowserAction
    ) -> RuntimeOperationScope:
        if (
            action_fingerprint(action) != action_fingerprint(self.action)
            or self.service.preview(self.preview.context.application_id, observed=session)
            != self.preview
        ):
            raise ValueError("Approved board launch no longer matches current evidence")
        return self.scope
