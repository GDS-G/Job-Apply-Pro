"""Current source, account and reviewed-answer proof for one application grant."""

from collections.abc import Callable
from datetime import timedelta
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorityApproval,
    ApplicationAuthorityContext,
    ApplicationAuthorityPreviewRequest,
    ApplicationAuthorization,
)
from job_apply_pro.domain.board_discovery import BoardSavedJobReview
from job_apply_pro.domain.browser import BrowserSessionSnapshot
from job_apply_pro.domain.job_discovery import LinkedInSavedJobReview
from job_apply_pro.domain.job_readiness import JobReadinessSnapshot
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.portals.board_adapters import BoardAdapter
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.services.browser_runtime import BrowserRuntimeService
from job_apply_pro.services.employer_handoff import EmployerHandoffService
from job_apply_pro.services.supervised_portals import SupervisedPortalService
from job_apply_pro.storage.application_authorization_context import answer_pin, scope_fingerprints
from job_apply_pro.storage.application_authorization_repository import (
    ApplicationAuthorizationRepository,
)
from job_apply_pro.storage.models import ApplicationAnswerRow, DocumentVersionRow


class ReadinessProtocol(Protocol):
    def snapshot(self, application_id: str) -> JobReadinessSnapshot: ...


class ApplicationAuthorityService:
    def __init__(
        self,
        sessions: Callable[[], Session],
        cipher: SensitiveDataCipher,
        repository: ApplicationAuthorizationRepository,
        readiness: ReadinessProtocol,
        browser: BrowserRuntimeService,
        supervised: SupervisedPortalService,
        employer: EmployerHandoffService,
    ) -> None:
        self.sessions, self.cipher, self.repository = sessions, cipher, repository
        self.readiness, self.browser, self.supervised, self.employer = (
            readiness,
            browser,
            supervised,
            employer,
        )

    def preview(
        self,
        application_id: str,
        request: ApplicationAuthorityPreviewRequest,
        *,
        observed: BrowserSessionSnapshot | None = None,
        allowed_final_receipt_id: str | None = None,
    ) -> ApplicationAuthorityContext:
        from job_apply_pro.storage.final_submission_repository import require_runtime_mutation

        current = self.readiness.snapshot(application_id)
        with self.sessions() as db:
            require_runtime_mutation(db, self.cipher, current.workflow_id, allowed_final_receipt_id)
        run = self.supervised.get(request.run_id)
        session = observed or self.browser.observe(run.browser_session_id)
        observation = session.observation
        if (
            current.status != "READY"
            or not current.supported
            or current.source is None
            or current.source_fingerprint is None
            or current.selection_review is None
            or run.workflow_id != current.workflow_id
            or session.workflow_id != current.workflow_id
            or session.id != run.browser_session_id
            or set(session.allowed_origins) != set(run.allowed_origins)
            or len(session.allowed_origins) != 1
            or observation is None
            or session.state.value not in {"ACTIVE", "USER_TAKEOVER"}
            or run.state.value in {"STOPPED", "SUBMISSION_CONFIRMED", "SUBMISSION_UNCERTAIN"}
        ):
            raise ValueError("A ready application and its exact current browser run are required")
        authority = observation.authority_context
        now = utc_now()
        if (
            authority is None
            or authority.current_url_fingerprint is None
            or observation.observed_at > now + timedelta(seconds=5)
            or now - observation.observed_at > timedelta(minutes=2)
            or observation.origin != session.allowed_origins[0]
        ):
            raise ValueError("Fresh exact browser account and URL evidence is required")
        if bool(request.destination_binding_id) != bool(request.destination_binding_revision):
            raise ValueError("Destination binding identity and revision must be paired")
        if request.destination_binding_id is not None:
            assert request.destination_binding_revision is not None
            binding = self.employer.validate_operation_binding(
                request.destination_binding_id, request.destination_binding_revision, session
            )
            if (
                binding.context.application_id != application_id
                or binding.run_id != run.id
                or binding.browser_session_id != session.id
            ):
                raise ValueError("Employer binding belongs to another application or browser")
        else:
            if observation.private_context is not None:
                raise ValueError("A private employer destination requires its reviewed binding")
            source = current.source
            if isinstance(source, (LinkedInSavedJobReview, BoardSavedJobReview)):
                portal = (
                    PortalKind.LINKEDIN
                    if isinstance(source, LinkedInSavedJobReview)
                    else source.portal
                )
                if portal != run.portal:
                    raise ValueError("Saved job provider differs from this application run")
                adapter = BoardAdapter(portal)
                expected = adapter.identify_job(source.source_url)
                actual = adapter.assess(observation, expected_job=expected)
                if actual.job != expected:
                    raise ValueError("Current application page has no exact saved job identity")
            elif run.portal is not PortalKind.GREENHOUSE or source.source_url != observation.url:
                raise ValueError(
                    "Current application destination needs exact source identity review"
                )
        if len(set(request.answer_ids)) != len(request.answer_ids):
            raise ValueError("Reviewed answer identities must be unique")
        with self.sessions() as db:
            rows = list(
                db.scalars(
                    select(ApplicationAnswerRow).where(
                        ApplicationAnswerRow.id.in_(request.answer_ids)
                    )
                )
            )
            if len(rows) != len(request.answer_ids) or any(
                row.application_id != application_id
                or row.profile_id != current.profile_id
                or row.job_id != current.job_id
                or row.status not in {"REVIEWED", "PROMOTED"}
                or row.reuse_permission not in {"APPLICATIONS", "ANY"}
                for row in rows
            ):
                raise ValueError("Every selected answer must belong to this application")
            pins = tuple(
                answer_pin(row, self.cipher) for row in sorted(rows, key=lambda row: row.id)
            )
            version_id = current.selection_review.document_version_id
            version = db.get(DocumentVersionRow, version_id)
            if version is None:
                raise ValueError("Selected immutable document is unavailable")
            readiness, evidence = scope_fingerprints(
                db, current.profile_id, application_id, current.job_id, pins, version_id
            )
        return ApplicationAuthorityContext(
            application_id=application_id,
            profile_id=current.profile_id,
            workflow_id=current.workflow_id,
            job_id=current.job_id,
            run_id=run.id,
            browser_session_id=session.id,
            portal=run.portal.value,
            profile_name=session.profile_name,
            engine=session.engine.value,
            origin=observation.origin,
            browser_context_id=authority.browser_context_id,
            account_context_fingerprint=authority.account_context_fingerprint,
            current_url_fingerprint=authority.current_url_fingerprint,
            source_fingerprint=current.source_fingerprint,
            readiness_fingerprint=readiness,
            evidence_fingerprint=evidence,
            document_version_id=version_id,
            document_sha256=version.sha256,
            destination_binding_id=request.destination_binding_id,
            destination_binding_revision=request.destination_binding_revision,
            answers=pins,
        )

    def refresh(
        self, grant: ApplicationAuthorization, *, observed: BrowserSessionSnapshot | None = None
    ) -> ApplicationAuthorityContext:
        return self.preview(
            grant.context.application_id,
            ApplicationAuthorityPreviewRequest(
                run_id=grant.context.run_id,
                answer_ids=tuple(pin.answer_id for pin in grant.context.answers),
                destination_binding_id=grant.effective_context.destination_binding_id,
                destination_binding_revision=grant.effective_context.destination_binding_revision,
            ),
            observed=observed,
        )

    def approve(
        self, application_id: str, approval: ApplicationAuthorityApproval
    ) -> ApplicationAuthorization:
        context = self.preview(
            application_id,
            ApplicationAuthorityPreviewRequest.model_validate(
                approval.model_dump(exclude={"authorization"})
            ),
        )
        return self.repository.create(context, approval.authorization, utc_now())
