from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Protocol
from urllib.parse import urljoin, urlsplit
from uuid import uuid4

from pydantic import AnyHttpUrl

from job_apply_pro.domain.application_routing import ApplicationRoute, FullApplicationAssessment
from job_apply_pro.domain.board_adapters import SupervisedBoardAssessment
from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserActionKind,
    BrowserActionResult,
    BrowserControlKind,
    BrowserObservation,
    BrowserObservedControl,
    BrowserPermission,
    BrowserSessionCreate,
    BrowserSessionSnapshot,
    BrowserSessionState,
    BrowserVerification,
    ConfirmationState,
    LocatorStrategy,
    SemanticLocator,
    VerificationKind,
)
from job_apply_pro.domain.greenhouse_form import (
    GreenhouseFormAction,
    GreenhouseFormStage,
    GreenhousePostconditionEvidence,
)
from job_apply_pro.domain.knowledge import CandidateDocumentVersionRecord
from job_apply_pro.domain.portals import (
    LinkedInJobIdentityReview,
    LinkedInJobPostingReview,
    PortalAdapterDefinition,
    PortalCapability,
    PortalInterventionReason,
    PortalKind,
    PortalPageMatch,
    SupervisedPortalCapture,
    SupervisedPortalDisposition,
    SupervisedPortalLinkCandidate,
    SupervisedPortalLinkNavigationApproval,
    SupervisedPortalLinkNavigationPreview,
    SupervisedPortalLinkNavigationReview,
    SupervisedPortalRunCreate,
    SupervisedPortalRunSnapshot,
    SupervisedPortalRunState,
    SupervisedPortalStepEvidence,
    SupervisedPortalSubmissionApproval,
)
from job_apply_pro.portals.application_routing import (
    ApplicationRoutingError,
    resolve_application_route,
)
from job_apply_pro.portals.board_adapters import SUPPORTED_BOARDS, BoardAdapter, BoardAdapterError
from job_apply_pro.portals.catalog import (
    PortalCatalog,
    PortalCatalogError,
    confirmation_identifier,
)
from job_apply_pro.portals.native_observation import native_observation_match
from job_apply_pro.services.full_application import FullApplicationService
from job_apply_pro.services.greenhouse_form import (
    GreenhouseFormContractError,
    GreenhouseFormContractService,
)


class SupervisedPortalError(RuntimeError):
    pass


class SupervisedPortalPolicyError(SupervisedPortalError):
    pass


class SupervisedPortalStateError(SupervisedPortalError):
    pass


class SupervisedPortalRepositoryProtocol(Protocol):
    def application_owned(self, workflow_id: str) -> bool: ...

    def save(self, run: SupervisedPortalRunSnapshot) -> SupervisedPortalRunSnapshot: ...

    def add_evidence(
        self, evidence: SupervisedPortalStepEvidence
    ) -> SupervisedPortalStepEvidence: ...

    def next_sequence(self, run_id: str) -> int: ...

    def get(self, run_id: str) -> SupervisedPortalRunSnapshot | None: ...

    def list_runs(self) -> list[SupervisedPortalRunSnapshot]: ...


class SupervisedBrowserProtocol(Protocol):
    def create_session(self, command: BrowserSessionCreate) -> BrowserSessionSnapshot: ...

    def get_session(self, session_id: str) -> BrowserSessionSnapshot: ...

    def resume(self, session_id: str) -> BrowserSessionSnapshot: ...

    def observe(self, session_id: str) -> BrowserSessionSnapshot: ...

    def takeover(self, session_id: str) -> BrowserSessionSnapshot: ...

    def execute_action(self, session_id: str, action: BrowserAction) -> BrowserActionResult: ...

    def stage_encrypted_upload(
        self,
        session_id: str,
        *,
        version_id: str,
        encrypted_path: str,
        file_name: str,
        expected_sha256: str,
    ) -> str: ...

    def clear_staged_uploads(self, session_id: str) -> None: ...

    def stop(self, session_id: str) -> BrowserSessionSnapshot: ...


_INTERVENTION_CAPABILITIES = {
    PortalCapability.LOGIN: PortalInterventionReason.LOGIN,
    PortalCapability.MFA: PortalInterventionReason.MFA,
    PortalCapability.CAPTCHA: PortalInterventionReason.CAPTCHA,
    PortalCapability.ASSESSMENT: PortalInterventionReason.ASSESSMENT,
}
_SUBMIT_PATTERN = re.compile(r"\b(?:submit(?: application)?|send application|apply now)\b", re.I)
_LINK_NAVIGATION_POLICY_VERSION = "reviewed-browser-link-navigation-v1"
_LINKEDIN_JOB_IDENTITY_POLICY_VERSION = "linkedin-job-identity-v1"
_LINKEDIN_JOB_POSTING_POLICY_VERSION = "linkedin-job-posting-v1"
_LINKEDIN_JOB_PATH = re.compile(r"^/jobs/view/([1-9][0-9]{0,18})/?$")


def parse_portal_allowlist(value: str) -> set[PortalKind]:
    allowed: set[PortalKind] = set()
    for item in value.split(","):
        normalized = item.strip().upper()
        if not normalized:
            continue
        try:
            portal = PortalKind(normalized)
        except ValueError as error:
            raise SupervisedPortalPolicyError(
                f"Unknown supervised portal allowlist entry: {normalized}"
            ) from error
        if portal is PortalKind.REFERENCE_ATS:
            raise SupervisedPortalPolicyError(
                "REFERENCE_ATS uses the dedicated deterministic adapter"
            )
        allowed.add(portal)
    return allowed


def _origin(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise SupervisedPortalPolicyError("Portal origins must use HTTP or HTTPS")
    if parsed.scheme == "http" and parsed.hostname not in {
        "127.0.0.1",
        "localhost",
        "::1",
    }:
        raise SupervisedPortalPolicyError("External supervised origins must use HTTPS")
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{parsed.hostname.casefold()}{port}"


def _portal_host_allowed(definition: PortalAdapterDefinition, url: str) -> bool:
    host = (urlsplit(url).hostname or "").casefold()
    if "*" in definition.domains:
        return bool(host)
    return any(host == value or host.endswith(f".{value}") for value in definition.domains)


class SupervisedPortalService:
    def __init__(
        self,
        repository: SupervisedPortalRepositoryProtocol,
        browser: SupervisedBrowserProtocol,
        catalog: PortalCatalog,
        *,
        enabled: bool,
        submission_enabled: bool,
        allowed_portals: set[PortalKind],
    ) -> None:
        self._repository = repository
        self._browser = browser
        self._catalog = catalog
        self._enabled = enabled
        self._submission_enabled = submission_enabled
        self._allowed_portals = allowed_portals
        self._greenhouse_forms = GreenhouseFormContractService()

    def start(self, command: SupervisedPortalRunCreate) -> SupervisedPortalRunSnapshot:
        if command.portal is PortalKind.GREENHOUSE:
            raise SupervisedPortalPolicyError(
                "Use the reviewed Greenhouse application launch route"
            )
        return self._start(command)

    def require_saved_board_launch(self, portal: PortalKind) -> None:
        if portal not in SUPPORTED_BOARDS:
            raise SupervisedPortalPolicyError("Saved board launch needs a supported board")
        self._require_portal_policy(portal)

    def start_reviewed_board(
        self, command: SupervisedPortalRunCreate, review_fingerprint: str
    ) -> SupervisedPortalRunSnapshot:
        self.require_saved_board_launch(command.portal)
        if command.allowed_origins or not re.fullmatch(r"[a-f0-9]{64}", review_fingerprint):
            raise SupervisedPortalPolicyError("Exact reviewed board launch is required")
        return self._start(command, launch_review_fingerprint=review_fingerprint)

    def finish_reviewed_board_launch(
        self, run_id: str, result: BrowserActionResult
    ) -> SupervisedPortalRunSnapshot:
        run = self._active(run_id)
        self.require_saved_board_launch(run.portal)
        if (
            result.session_id != run.browser_session_id
            or not result.verified
            or result.action.verification.kind is not VerificationKind.APPLICATION_STARTED
        ):
            raise SupervisedPortalPolicyError("Exact verified application start is required")
        return self._finish_link_navigation(run, result, action_kind=BrowserActionKind.CLICK)

    def start_reviewed_greenhouse(
        self, command: SupervisedPortalRunCreate, review_fingerprint: str
    ) -> SupervisedPortalRunSnapshot:
        if command.portal is not PortalKind.GREENHOUSE:
            raise SupervisedPortalPolicyError("Reviewed Greenhouse launch accepts GREENHOUSE only")
        if not re.fullmatch(r"[a-f0-9]{64}", review_fingerprint):
            raise SupervisedPortalPolicyError("Reviewed Greenhouse launch fingerprint is invalid")
        return self._start(command, launch_review_fingerprint=review_fingerprint)

    def _start(
        self,
        command: SupervisedPortalRunCreate,
        *,
        launch_review_fingerprint: str | None = None,
    ) -> SupervisedPortalRunSnapshot:
        self._require_portal_policy(command.portal)
        definition = self._catalog.get(command.portal)
        start_url = str(command.start_url)
        if not _portal_host_allowed(definition, start_url):
            raise SupervisedPortalPolicyError(
                f"{definition.display_name} does not allow the requested start domain"
            )
        allowed_origins = sorted(
            {_origin(start_url), *(_origin(value) for value in command.allowed_origins)}
        )
        session = self._browser.create_session(
            BrowserSessionCreate(
                workflow_id=command.workflow_id,
                start_url=command.start_url,
                engine=command.engine,
                profile_name=command.profile_name,
                headless=False,
                allowed_origins=allowed_origins,
            )
        )
        observation = session.observation
        if observation is None:
            raise SupervisedPortalStateError("Browser session did not produce an observation")
        match, state, disposition, reasons = self._classify(command.portal, observation)
        takeover = self._browser.takeover(session.id)
        now = datetime.now(UTC)
        run = SupervisedPortalRunSnapshot(
            id=str(uuid4()),
            portal=command.portal,
            workflow_id=command.workflow_id,
            browser_session_id=session.id,
            state=state,
            current_url=observation.url,
            allowed_origins=takeover.allowed_origins,
            page_fingerprint=observation.page_fingerprint,
            current_match=match,
            disposition=disposition,
            intervention_reasons=reasons,
            evidence=[],
            created_at=now,
            updated_at=now,
        )
        self._repository.save(run)
        self._record_evidence(
            run,
            before=launch_review_fingerprint or observation.page_fingerprint,
            after=observation.page_fingerprint,
            action_kind=None,
            verified=match is not None,
        )
        saved = self._repository.get(run.id)
        if saved is None:  # pragma: no cover - protected by repository transaction
            raise LookupError(f"Supervised portal run {run.id} was not found")
        return self._with_runtime_observation(saved, observation)

    def review_employer_source(self, run_id: str) -> dict[str, object]:
        """Reuse the exact provider extractor rather than matching URL/title guesses."""
        run = self.get(run_id)
        if run.portal is PortalKind.LINKEDIN:
            posting = self.review_linkedin_job_posting(run_id)
        else:
            reviewer = getattr(self, "review_board_assessment", None)
            if reviewer is None:
                raise SupervisedPortalPolicyError("This provider has no captured source reviewer")
            reviewed = reviewer(run_id)
            posting = reviewed.assessment.posting
            if posting is None:
                raise SupervisedPortalPolicyError("Capture one complete provider job posting first")
        return {
            "external_id": posting.external_id,
            "title": posting.title,
            "employer": posting.employer,
            "location": posting.location,
            "description": posting.description,
            "source_url": str(posting.source_url),
        }

    def adopt_employer_target(
        self, session: BrowserSessionSnapshot, *, admission_fingerprint: str
    ) -> SupervisedPortalRunSnapshot:
        """Capture an already admitted private target without granting any mutation."""
        from job_apply_pro.portals.application_routing import portal_for_url

        current = self._browser.get_session(session.id)
        observation = current.observation
        if (
            current != session
            or observation is None
            or observation.private_context is None
            or current.allowed_origins != [observation.origin]
            or not re.fullmatch(r"[a-f0-9]{64}", admission_fingerprint)
        ):
            raise SupervisedPortalPolicyError(
                "An exact admitted private target session is required"
            )
        for existing in self._repository.list_runs():
            if existing.browser_session_id == session.id:
                return self.get(existing.id)
        portal = portal_for_url(observation.url)
        self._require_portal_policy(portal)
        match, state, disposition, reasons = self._classify(portal, observation)
        self._browser.takeover(session.id)
        now = datetime.now(UTC)
        run = SupervisedPortalRunSnapshot(
            id=str(uuid4()),
            portal=portal,
            workflow_id=session.workflow_id,
            browser_session_id=session.id,
            state=state,
            current_url=observation.url,
            allowed_origins=session.allowed_origins,
            page_fingerprint=observation.page_fingerprint,
            current_match=match,
            disposition=disposition,
            intervention_reasons=reasons,
            evidence=[],
            created_at=now,
            updated_at=now,
        )
        self._repository.save(run)
        self._record_evidence(
            run,
            before=admission_fingerprint,
            after=observation.page_fingerprint,
            action_kind=None,
            verified=match is not None,
        )
        return self._with_runtime_observation(self.get(run.id), observation)

    def capture(self, run_id: str, command: SupervisedPortalCapture) -> SupervisedPortalRunSnapshot:
        run = self._active(run_id)
        if command.prior_page_fingerprint != run.page_fingerprint:
            raise SupervisedPortalStateError(
                "Portal page fingerprint changed; refresh before capturing the next step"
            )
        session = self._browser.resume(run.browser_session_id)
        observation = session.observation
        if observation is None:
            self._browser.takeover(run.browser_session_id)
            raise SupervisedPortalStateError("Browser session did not produce an observation")
        try:
            self._require_allowed_observation(run.allowed_origins, observation.origin)
            match, state, disposition, reasons = self._classify(run.portal, observation)
        except Exception:
            self._browser.takeover(run.browser_session_id)
            raise
        trace_path = run.trace_path
        if state is SupervisedPortalRunState.SUBMISSION_CONFIRMED:
            stopped = self._browser.stop(run.browser_session_id)
            trace_path = stopped.trace_path
        else:
            self._browser.takeover(run.browser_session_id)
        updated = run.model_copy(
            update={
                "state": state,
                "current_url": observation.url,
                "page_fingerprint": observation.page_fingerprint,
                "current_match": match,
                "disposition": disposition,
                "intervention_reasons": reasons,
                "trace_path": trace_path,
                "updated_at": datetime.now(UTC),
            }
        )
        self._repository.save(updated)
        self._record_evidence(
            updated,
            before=run.page_fingerprint,
            after=observation.page_fingerprint,
            action_kind=None,
            verified=match is not None,
        )
        return self._with_runtime_observation(self.get(run_id), observation)

    def review_board_assessment(self, run_id: str) -> SupervisedBoardAssessment:
        """Read a fresh captured board page without action, resume or durable state change."""
        run = self._active(run_id)
        self._require_portal_policy(run.portal)
        if run.portal not in SUPPORTED_BOARDS:
            raise SupervisedPortalPolicyError("No board adapter is available for this portal")
        if run.state is SupervisedPortalRunState.SUBMISSION_UNCERTAIN:
            raise SupervisedPortalStateError("Reconcile the uncertain submission before replanning")

        def require_bound_session(session: BrowserSessionSnapshot) -> None:
            if (
                session.id != run.browser_session_id
                or session.workflow_id != run.workflow_id
                or session.current_url != run.current_url
                or set(session.allowed_origins) != set(run.allowed_origins)
                or session.state is not BrowserSessionState.USER_TAKEOVER
            ):
                raise SupervisedPortalStateError(
                    "Board assessment requires the exact captured user-takeover session"
                )

        require_bound_session(self._browser.get_session(run.browser_session_id))
        fresh = self._browser.observe(run.browser_session_id)
        require_bound_session(fresh)
        observation = fresh.observation
        if observation is None:
            raise SupervisedPortalStateError("Browser session did not produce an observation")
        self._require_allowed_observation(run.allowed_origins, observation.origin)
        if (
            observation.page_fingerprint != run.page_fingerprint
            or observation.url != run.current_url
        ):
            raise SupervisedPortalStateError(
                "Board page changed; capture the current page before reviewing it"
            )
        try:
            assessment = BoardAdapter(run.portal).assess(observation)
        except BoardAdapterError as error:
            raise SupervisedPortalPolicyError(str(error)) from error
        payload = {
            "run_id": run.id,
            "browser_session_id": run.browser_session_id,
            "workflow_id": run.workflow_id,
            "captured_at": observation.observed_at.isoformat(),
            "assessment": assessment.model_dump(mode="json"),
        }
        return SupervisedBoardAssessment(
            run_id=run.id,
            browser_session_id=run.browser_session_id,
            assessment=assessment,
            captured_at=observation.observed_at,
            review_fingerprint=hashlib.sha256(
                json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
        )

    def review_linkedin_job_identity(self, run_id: str) -> LinkedInJobIdentityReview:
        """Review one exact current LinkedIn job identity without importing or mutating."""

        run = self._active(run_id)
        self._require_portal_policy(run.portal)
        if run.portal is not PortalKind.LINKEDIN:
            raise SupervisedPortalPolicyError("LinkedIn job review accepts LINKEDIN runs only")
        session = self._browser.get_session(run.browser_session_id)
        if session.state is not BrowserSessionState.USER_TAKEOVER:
            raise SupervisedPortalStateError(
                "LinkedIn job review requires a captured user-takeover session"
            )
        observation = self._browser.observe(run.browser_session_id).observation
        if observation is None:
            raise SupervisedPortalStateError("Browser session did not produce an observation")
        self._require_allowed_observation(run.allowed_origins, observation.origin)
        if (
            observation.page_fingerprint != run.page_fingerprint
            or observation.url != run.current_url
        ):
            raise SupervisedPortalStateError(
                "LinkedIn page changed; capture the current page before reviewing its identity"
            )
        match = run.current_match
        if (
            match is None
            or match.portal is not PortalKind.LINKEDIN
            or match.capability is not PortalCapability.JOB_EXTRACTION
            or match.page_type != "JOB_DETAIL"
            or match.page_fingerprint != run.page_fingerprint
        ):
            raise SupervisedPortalPolicyError(
                "The captured LinkedIn page is not a reviewed job-detail page"
            )
        parsed = urlsplit(observation.url)
        host = (parsed.hostname or "").casefold()
        path_match = _LINKEDIN_JOB_PATH.fullmatch(parsed.path)
        try:
            port = parsed.port
        except ValueError as error:
            raise SupervisedPortalPolicyError(
                "LinkedIn job review requires a plain canonical /jobs/view/<id> HTTPS URL"
            ) from error
        if (
            parsed.scheme != "https"
            or host not in {"linkedin.com", "www.linkedin.com"}
            or port not in {None, 443}
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or path_match is None
        ):
            raise SupervisedPortalPolicyError(
                "LinkedIn job review requires a plain canonical /jobs/view/<id> HTTPS URL"
            )
        h1 = [heading.text for heading in observation.headings if heading.level == 1]
        if len(h1) != 1 or not h1[0].strip() or len(h1[0].strip()) > 200:
            raise SupervisedPortalPolicyError(
                "LinkedIn job review requires exactly one visible bounded H1 title"
            )
        title = " ".join(h1[0].split())
        payload = {
            "policy_version": _LINKEDIN_JOB_IDENTITY_POLICY_VERSION,
            "run_id": run.id,
            "browser_session_id": run.browser_session_id,
            "source_url": observation.url,
            "external_id": path_match.group(1),
            "title": title,
            "page_fingerprint": observation.page_fingerprint,
            "captured_at": observation.observed_at.isoformat(),
        }
        review_fingerprint = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        return LinkedInJobIdentityReview.model_validate(
            {**payload, "review_fingerprint": review_fingerprint}
        )

    def review_linkedin_job_posting(self, run_id: str) -> LinkedInJobPostingReview:
        """Review one exact structured LinkedIn posting without importing or mutating."""

        identity = self.review_linkedin_job_identity(run_id)
        run = self._active(run_id)
        match = run.current_match
        if (
            run.page_fingerprint != identity.page_fingerprint
            or run.current_url != str(identity.source_url)
            or run.browser_session_id != identity.browser_session_id
            or match is None
            or match.portal is not PortalKind.LINKEDIN
            or match.capability is not PortalCapability.JOB_EXTRACTION
            or match.page_type != "JOB_DETAIL"
            or match.page_fingerprint != identity.page_fingerprint
        ):
            raise SupervisedPortalStateError(
                "LinkedIn capture changed during identity review; capture the current page again"
            )
        session = self._browser.get_session(run.browser_session_id)
        if session.state is not BrowserSessionState.USER_TAKEOVER:
            raise SupervisedPortalStateError(
                "LinkedIn posting review requires a captured user-takeover session"
            )
        observation = self._browser.observe(run.browser_session_id).observation
        if observation is None:
            raise SupervisedPortalStateError("Browser session did not produce an observation")
        self._require_allowed_observation(run.allowed_origins, observation.origin)
        if observation.page_fingerprint != identity.page_fingerprint or observation.url != str(
            identity.source_url
        ):
            raise SupervisedPortalStateError(
                "LinkedIn page changed; capture and review the current page again"
            )
        if (
            not observation.structured_job_postings_complete
            or len(observation.structured_job_postings) != 1
        ):
            raise SupervisedPortalPolicyError(
                "LinkedIn posting review requires exactly one bounded JobPosting record"
            )
        posting = observation.structured_job_postings[0]
        if posting.source_url is None and posting.identifier is None:
            raise SupervisedPortalPolicyError(
                "LinkedIn structured posting requires an explicit URL or job identifier"
            )
        if posting.title != identity.title:
            raise SupervisedPortalPolicyError(
                "LinkedIn structured title does not match the visible reviewed title"
            )
        if posting.source_url is not None and posting.source_url != str(identity.source_url):
            raise SupervisedPortalPolicyError(
                "LinkedIn structured URL does not match the canonical reviewed URL"
            )
        if posting.identifier is not None and posting.identifier != identity.external_id:
            raise SupervisedPortalPolicyError(
                "LinkedIn structured identifier does not match the reviewed job identifier"
            )
        description_hash = hashlib.sha256(posting.description.encode()).hexdigest()
        payload = {
            "policy_version": _LINKEDIN_JOB_POSTING_POLICY_VERSION,
            "run_id": identity.run_id,
            "browser_session_id": identity.browser_session_id,
            "source_url": str(identity.source_url),
            "external_id": identity.external_id,
            "title": identity.title,
            "employer": posting.employer,
            "location": posting.location,
            "description": posting.description,
            "description_hash": description_hash,
            "identity_review_fingerprint": identity.review_fingerprint,
            "page_fingerprint": observation.page_fingerprint,
            "captured_at": observation.observed_at.isoformat(),
        }
        review_fingerprint = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        return LinkedInJobPostingReview.model_validate(
            {**payload, "review_fingerprint": review_fingerprint}
        )

    def _review_application_observation(
        self, run_id: str, review: SupervisedPortalLinkNavigationReview
    ) -> tuple[SupervisedPortalRunSnapshot, BrowserObservation]:
        """Re-observe for planning only; never resume, navigate or expand a session boundary."""
        run = self._active(run_id)
        self._require_portal_policy(run.portal)
        if run.state is SupervisedPortalRunState.SUBMISSION_UNCERTAIN:
            raise SupervisedPortalStateError("Reconcile the uncertain submission before replanning")
        session = self._browser.get_session(run.browser_session_id)
        if session.state is not BrowserSessionState.USER_TAKEOVER:
            raise SupervisedPortalStateError(
                "Application planning requires a captured takeover session"
            )
        observation = self._browser.observe(run.browser_session_id).observation
        if observation is None:
            raise SupervisedPortalStateError("Browser session did not produce an observation")
        self._require_allowed_observation(run.allowed_origins, observation.origin)
        if (
            observation.page_fingerprint != run.page_fingerprint
            or observation.page_fingerprint != review.expected_page_fingerprint
            or observation.url != run.current_url
        ):
            raise SupervisedPortalStateError(
                "Application page changed; capture and review it again"
            )
        return run, observation

    def preview_application_route(
        self, run_id: str, control_key: str, review: SupervisedPortalLinkNavigationReview
    ) -> ApplicationRoute:
        run, observation = self._review_application_observation(run_id, review)
        match = run.current_match
        if (
            observation.page_type == "UNKNOWN"
            and match is not None
            and match.portal is run.portal
            and match.page_fingerprint == observation.page_fingerprint
            and match.capability
            in {PortalCapability.JOB_EXTRACTION, PortalCapability.APPLICATION_LAUNCH}
            and match.page_type in {"JOB_DETAIL", "APPLICATION_LAUNCH"}
        ):
            # Provider-derived metadata is separate from a site's optional data-page-type tag.
            observation = observation.model_copy(update={"page_type": match.page_type})
        try:
            return resolve_application_route(
                run.portal, observation, control_key, approved_origins=run.allowed_origins
            )
        except ApplicationRoutingError as error:
            raise SupervisedPortalPolicyError(str(error)) from error

    def review_full_application_form(
        self, run_id: str, review: SupervisedPortalLinkNavigationReview
    ) -> FullApplicationAssessment:
        run, observation = self._review_application_observation(run_id, review)
        try:
            return FullApplicationService().assess(
                run.portal, observation, approved_origins=run.allowed_origins
            )
        except (ApplicationRoutingError, GreenhouseFormContractError) as error:
            raise SupervisedPortalPolicyError(str(error)) from error

    def preview_reviewed_link_navigation(
        self,
        run_id: str,
        control_key: str,
        review: SupervisedPortalLinkNavigationReview,
    ) -> SupervisedPortalLinkNavigationPreview:
        run = self._active(run_id)
        self._require_portal_policy(run.portal)
        if review.expected_page_fingerprint != run.page_fingerprint:
            raise SupervisedPortalStateError(
                "Link-navigation page changed; capture and review the current page again"
            )
        observed = self._browser.observe(run.browser_session_id).observation
        if observed is None:
            raise SupervisedPortalStateError("Browser session did not produce an observation")
        preview, _ = self._prove_reviewed_link_navigation(run, observed, control_key)
        return preview

    def navigate_reviewed_link(
        self,
        run_id: str,
        control_key: str,
        approval: SupervisedPortalLinkNavigationApproval,
    ) -> SupervisedPortalRunSnapshot:
        run = self._active(run_id)
        self._require_portal_policy(run.portal)
        observed = self._browser.observe(run.browser_session_id).observation
        if observed is None:
            raise SupervisedPortalStateError("Browser session did not produce an observation")
        preview, target_url = self._prove_reviewed_link_navigation(run, observed, control_key)
        if approval.expected_review_fingerprint != preview.review_fingerprint:
            raise SupervisedPortalStateError(
                "Reviewed link changed; capture and review the current page again"
            )
        resumed = self._browser.resume(run.browser_session_id)
        before = resumed.observation
        if before is None:
            self._takeover_if_active(run.browser_session_id)
            raise SupervisedPortalStateError("Browser session did not produce an observation")
        try:
            current_preview, current_target = self._prove_reviewed_link_navigation(
                run, before, control_key
            )
            if (
                current_preview.review_fingerprint != approval.expected_review_fingerprint
                or current_target != target_url
            ):
                raise SupervisedPortalStateError(
                    "Reviewed link changed; capture and review the current page again"
                )
            action = BrowserAction(
                kind=BrowserActionKind.NAVIGATE,
                url=AnyHttpUrl(current_target),
                intended_result="Navigate directly to the exact reviewed link target",
                verification=BrowserVerification(
                    kind=VerificationKind.URL_EQUALS,
                    value=current_target,
                ),
            )
            result = self._browser.execute_action(run.browser_session_id, action)
            return self._finish_link_navigation(run, result)
        except Exception:
            self._takeover_if_active(run.browser_session_id)
            raise

    def upload_reviewed_greenhouse_document(
        self,
        run_id: str,
        *,
        form_review_fingerprint: str,
        control_key: str,
        document: CandidateDocumentVersionRecord,
    ) -> SupervisedPortalRunSnapshot:
        run, before, control = self._review_greenhouse_control(
            run_id,
            form_review_fingerprint=form_review_fingerprint,
            control_key=control_key,
            expected_action=GreenhouseFormAction.REVIEW_DOCUMENT_UPLOAD,
        )
        try:
            staged_path = self._browser.stage_encrypted_upload(
                run.browser_session_id,
                version_id=document.id,
                encrypted_path=document.storage_path,
                file_name=document.file_name,
                expected_sha256=document.sha256,
            )
            action = BrowserAction(
                kind=BrowserActionKind.UPLOAD,
                locator=control.locator,
                file_path=staged_path,
                preconditions=[
                    BrowserVerification(
                        kind=VerificationKind.LOCATOR_VISIBLE,
                        locator=control.locator,
                    )
                ],
                intended_result="Upload the exact reviewed immutable application document",
                verification=BrowserVerification(kind=VerificationKind.NONE),
                permission=BrowserPermission.ELEVATED,
                confirmation=ConfirmationState.CONFIRMED,
                sensitive_value=True,
            )
            result = self._browser.execute_action(run.browser_session_id, action)
            postcondition = self._greenhouse_forms.verify_upload(
                before,
                result,
                control_key=control_key,
                expected_file_name=document.file_name,
            )
            return self._finish_greenhouse_action(run, result, postcondition)
        except Exception:
            self._takeover_if_active(run.browser_session_id)
            raise
        finally:
            self._browser.clear_staged_uploads(run.browser_session_id)

    def navigate_reviewed_greenhouse_form(
        self,
        run_id: str,
        *,
        form_review_fingerprint: str,
        control_key: str,
    ) -> SupervisedPortalRunSnapshot:
        run, before, control = self._review_greenhouse_control(
            run_id,
            form_review_fingerprint=form_review_fingerprint,
            control_key=control_key,
            expected_action=GreenhouseFormAction.REVIEW_NAVIGATION,
        )
        try:
            action = BrowserAction(
                kind=BrowserActionKind.CLICK,
                locator=control.locator,
                preconditions=[
                    BrowserVerification(
                        kind=VerificationKind.LOCATOR_VISIBLE,
                        locator=control.locator,
                    )
                ],
                intended_result="Advance the exact reviewed Greenhouse form by one control",
                verification=BrowserVerification(kind=VerificationKind.NONE),
                permission=BrowserPermission.ELEVATED,
                confirmation=ConfirmationState.CONFIRMED,
            )
            result = self._browser.execute_action(run.browser_session_id, action)
            postcondition = self._greenhouse_forms.verify_navigation(
                before,
                result,
                expected_review_fingerprint=form_review_fingerprint,
            )
            return self._finish_greenhouse_action(run, result, postcondition)
        except Exception:
            self._takeover_if_active(run.browser_session_id)
            raise

    def submit(
        self, run_id: str, approval: SupervisedPortalSubmissionApproval
    ) -> SupervisedPortalRunSnapshot:
        run = self._active(run_id)
        if self._repository.application_owned(run.workflow_id):
            raise SupervisedPortalPolicyError(
                "Saved applications require the separate exact final-submission review"
            )
        self._require_portal_policy(run.portal)
        if not self._submission_enabled:
            raise SupervisedPortalPolicyError(
                "Supervised final submission is disabled by local policy"
            )
        if run.state is not SupervisedPortalRunState.READY_TO_SUBMIT:
            raise SupervisedPortalStateError("Portal run is not ready for final submission")
        if approval.review_fingerprint != run.page_fingerprint:
            raise SupervisedPortalStateError(
                "Submission review fingerprint changed; capture and review again"
            )
        if approval.confirmation_phrase != "SUBMIT APPLICATION":
            raise SupervisedPortalPolicyError("Submission confirmation phrase is invalid")
        resumed = self._browser.resume(run.browser_session_id)
        observation = resumed.observation
        if observation is None:
            self._browser.takeover(run.browser_session_id)
            raise SupervisedPortalStateError("Browser session did not produce an observation")
        if observation.page_fingerprint != run.page_fingerprint:
            self._browser.takeover(run.browser_session_id)
            raise SupervisedPortalStateError(
                "Submission page changed after approval; capture and review again"
            )
        try:
            self._require_allowed_observation(run.allowed_origins, observation.origin)
            exact_greenhouse_control_key = None
            if run.portal is PortalKind.GREENHOUSE:
                if approval.greenhouse_form_review_fingerprint is None:
                    raise SupervisedPortalPolicyError(
                        "Greenhouse final submission requires the current form review"
                    )
                exact_greenhouse_control_key = self._greenhouse_submission_control(
                    observation,
                    approval.greenhouse_form_review_fingerprint,
                ).control_key
            elif approval.greenhouse_form_review_fingerprint is not None:
                raise SupervisedPortalPolicyError(
                    "Greenhouse form review is invalid for another portal"
                )
            action = self._submission_action(
                observation.controls,
                exact_control_key=exact_greenhouse_control_key,
            )
            result = self._browser.execute_action(run.browser_session_id, action)
        except Exception:
            self._browser.takeover(run.browser_session_id)
            raise
        after = result.observation
        try:
            self._require_allowed_observation(run.allowed_origins, after.origin)
        except SupervisedPortalPolicyError:
            match = None
            state = SupervisedPortalRunState.SUBMISSION_UNCERTAIN
            disposition = SupervisedPortalDisposition.CONFIRMATION_UNCERTAIN
            reasons = [PortalInterventionReason.USER_TAKEOVER]
        else:
            match, state, disposition, reasons = self._classify(run.portal, after)
        if not result.verified or state is not SupervisedPortalRunState.SUBMISSION_CONFIRMED:
            state = SupervisedPortalRunState.SUBMISSION_UNCERTAIN
            disposition = SupervisedPortalDisposition.CONFIRMATION_UNCERTAIN
            reasons = [PortalInterventionReason.USER_TAKEOVER]
            self._browser.takeover(run.browser_session_id)
            trace_path = run.trace_path
        else:
            stopped = self._browser.stop(run.browser_session_id)
            trace_path = stopped.trace_path
        updated = run.model_copy(
            update={
                "state": state,
                "current_url": after.url,
                "page_fingerprint": after.page_fingerprint,
                "current_match": match,
                "disposition": disposition,
                "intervention_reasons": reasons,
                "trace_path": trace_path,
                "updated_at": datetime.now(UTC),
            }
        )
        self._repository.save(updated)
        self._record_evidence(
            updated,
            before=run.page_fingerprint,
            after=after.page_fingerprint,
            action_kind=BrowserActionKind.CLICK,
            verified=result.verified and state is SupervisedPortalRunState.SUBMISSION_CONFIRMED,
        )
        return self.get(run_id)

    def _greenhouse_submission_control(
        self,
        observation: BrowserObservation,
        form_review_fingerprint: str,
    ) -> BrowserObservedControl:
        try:
            assessment = self._greenhouse_forms.assess(observation)
        except GreenhouseFormContractError as error:
            raise SupervisedPortalStateError(
                "Current page is not a recognized Greenhouse submission review"
            ) from error
        if assessment.review_fingerprint != form_review_fingerprint:
            raise SupervisedPortalStateError(
                "Greenhouse form review changed; capture and review again"
            )
        contracts = [
            item
            for item in assessment.controls
            if item.action is GreenhouseFormAction.FINAL_SUBMISSION_GATE
        ]
        if assessment.stage is not GreenhouseFormStage.REVIEW or len(contracts) != 1:
            raise SupervisedPortalPolicyError(
                "Greenhouse final submission requires exactly one reviewed submit control"
            )
        observed = [
            item
            for item in observation.controls
            if item.control_key == contracts[0].control_key and item.locator is not None
        ]
        if len(observed) != 1:
            raise SupervisedPortalPolicyError(
                "The reviewed Greenhouse submit control is missing, ambiguous, or unlocatable"
            )
        return observed[0]

    def stop(self, run_id: str) -> SupervisedPortalRunSnapshot:
        run = self._active(run_id)
        stopped = self._browser.stop(run.browser_session_id)
        updated = run.model_copy(
            update={
                "state": SupervisedPortalRunState.STOPPED,
                "disposition": SupervisedPortalDisposition.STOPPED,
                "intervention_reasons": [],
                "trace_path": stopped.trace_path,
                "updated_at": datetime.now(UTC),
            }
        )
        self._repository.save(updated)
        self._record_evidence(
            updated,
            before=run.page_fingerprint,
            after=run.page_fingerprint,
            action_kind=None,
            verified=True,
        )
        return self.get(run_id)

    def get(self, run_id: str) -> SupervisedPortalRunSnapshot:
        run = self._repository.get(run_id)
        if run is None:
            raise LookupError(f"Supervised portal run {run_id} was not found")
        session = self._browser.get_session(run.browser_session_id)
        observation = session.observation
        if observation is None or observation.page_fingerprint != run.page_fingerprint:
            return run.model_copy(update={"observed_controls": [], "greenhouse_form": None})
        return self._with_runtime_observation(run, observation)

    def _with_runtime_observation(
        self, run: SupervisedPortalRunSnapshot, observation: BrowserObservation
    ) -> SupervisedPortalRunSnapshot:
        greenhouse_form = None
        if run.portal is PortalKind.GREENHOUSE:
            try:
                greenhouse_form = self._greenhouse_forms.assess(observation)
            except GreenhouseFormContractError:
                greenhouse_form = None
        return run.model_copy(
            update={
                "observed_controls": observation.controls,
                "reviewed_links": self._reviewed_link_candidates(run, observation),
                "greenhouse_form": greenhouse_form,
            }
        )

    def _reviewed_link_candidates(
        self, run: SupervisedPortalRunSnapshot, observation: BrowserObservation
    ) -> list[SupervisedPortalLinkCandidate]:
        candidates: list[SupervisedPortalLinkCandidate] = []
        for control_key in dict.fromkeys(control.control_key for control in observation.controls):
            try:
                candidate, _ = self._reviewed_link_target(run, observation, control_key)
            except SupervisedPortalError:
                continue
            candidates.append(candidate)
        return candidates

    def _prove_reviewed_link_navigation(
        self,
        run: SupervisedPortalRunSnapshot,
        observation: BrowserObservation,
        control_key: str,
    ) -> tuple[SupervisedPortalLinkNavigationPreview, str]:
        if observation.page_fingerprint != run.page_fingerprint:
            raise SupervisedPortalStateError(
                "Link-navigation page changed; capture and review the current page again"
            )
        self._require_allowed_observation(run.allowed_origins, observation.origin)
        candidate, target_url = self._reviewed_link_target(run, observation, control_key)
        payload = {
            "policy_version": _LINK_NAVIGATION_POLICY_VERSION,
            "run_id": run.id,
            "browser_session_id": run.browser_session_id,
            "portal": run.portal.value,
            "allowed_origins": sorted(run.allowed_origins),
            "source_url": observation.url,
            "source_origin": observation.origin,
            "source_page_type": observation.page_type,
            "source_page_fingerprint": observation.page_fingerprint,
            "control_key": candidate.control_key,
            "label": candidate.label,
            "target_url": target_url,
        }
        review_fingerprint = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        return (
            SupervisedPortalLinkNavigationPreview(
                run_id=run.id,
                browser_session_id=run.browser_session_id,
                control_key=candidate.control_key,
                label=candidate.label,
                source_page_type=observation.page_type,
                target_origin=candidate.target_origin,
                target_path=candidate.target_path,
                page_fingerprint=observation.page_fingerprint,
                review_fingerprint=review_fingerprint,
                notice=(
                    "Approval navigates directly to this exact reviewed target instead of "
                    "activating the page link. Redirects and changed pages fail closed."
                ),
            ),
            target_url,
        )

    def _reviewed_link_target(
        self,
        run: SupervisedPortalRunSnapshot,
        observation: BrowserObservation,
        control_key: str,
    ) -> tuple[SupervisedPortalLinkCandidate, str]:
        if (
            run.portal is PortalKind.GREENHOUSE
            or run.state is not SupervisedPortalRunState.AWAITING_USER
        ):
            raise SupervisedPortalPolicyError(
                "Reviewed direct-link navigation is unavailable in this portal state"
            )
        if not control_key or len(control_key) > 200:
            raise SupervisedPortalPolicyError("Reviewed link control key is invalid")
        controls = [
            control for control in observation.controls if control.control_key == control_key
        ]
        if len(controls) != 1:
            raise SupervisedPortalPolicyError(
                "Reviewed link must identify exactly one observed control"
            )
        control = controls[0]
        if (
            control.kind is not BrowserControlKind.LINK
            or control.tag.casefold() != "a"
            or not control.visible
            or control.disabled
            or control.busy
            or control.inert
            or control.accessibility_hidden
            or control.href_has_query
            or control.href_has_fragment
            or control.href_has_credentials
            or control.href_download
        ):
            raise SupervisedPortalPolicyError(
                "Observed control is outside the reviewed direct-link contract"
            )
        label = (control.label or control.text).strip()
        href = control.resolved_href or control.href
        if not label or not href:
            raise SupervisedPortalPolicyError(
                "Reviewed link requires one visible label and direct target"
            )
        try:
            raw_target = urljoin(observation.url, href)
            parsed = urlsplit(raw_target)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError
            target_url = str(AnyHttpUrl(raw_target))
            target_origin = _origin(target_url)
        except (TypeError, ValueError):
            raise SupervisedPortalPolicyError(
                "Reviewed link target must be one plain HTTP or HTTPS URL"
            ) from None
        definition = self._catalog.get(run.portal)
        if (
            len(target_url) > 500
            or target_url == observation.url
            or target_origin not in run.allowed_origins
            or not _portal_host_allowed(definition, target_url)
        ):
            raise SupervisedPortalPolicyError(
                "Reviewed link target is outside this portal session boundary"
            )
        target_path = urlsplit(target_url).path or "/"
        if len(target_path) > 500:
            raise SupervisedPortalPolicyError("Reviewed link target path is too long")
        return (
            SupervisedPortalLinkCandidate(
                control_key=control.control_key,
                label=label,
                target_origin=target_origin,
                target_path=target_path,
            ),
            target_url,
        )

    def _finish_link_navigation(
        self,
        run: SupervisedPortalRunSnapshot,
        result: BrowserActionResult,
        *,
        action_kind: BrowserActionKind = BrowserActionKind.NAVIGATE,
    ) -> SupervisedPortalRunSnapshot:
        after = result.observation
        allowed = True
        try:
            self._require_allowed_observation(run.allowed_origins, after.origin)
        except SupervisedPortalPolicyError:
            allowed = False
        match, state, disposition, reasons = self._classify(run.portal, after)
        verified = result.verified and allowed and match is not None
        if not verified:
            state = SupervisedPortalRunState.INTERVENTION_REQUIRED
            disposition = SupervisedPortalDisposition.MANUAL_INTERVENTION_REQUIRED
            reasons = [PortalInterventionReason.SITE_CHANGED]
        updated = run.model_copy(
            update={
                "state": state,
                "current_url": after.url,
                "page_fingerprint": after.page_fingerprint,
                "current_match": match,
                "disposition": disposition,
                "intervention_reasons": reasons,
                "updated_at": datetime.now(UTC),
            }
        )
        self._repository.save(updated)
        self._record_evidence(
            updated,
            before=run.page_fingerprint,
            after=after.page_fingerprint,
            action_kind=action_kind,
            verified=verified,
        )
        self._takeover_if_active(run.browser_session_id)
        return self._with_runtime_observation(self.get(run.id), after)

    def _review_greenhouse_control(
        self,
        run_id: str,
        *,
        form_review_fingerprint: str,
        control_key: str,
        expected_action: GreenhouseFormAction,
    ) -> tuple[SupervisedPortalRunSnapshot, BrowserObservation, BrowserObservedControl]:
        run = self._active(run_id)
        self._require_portal_policy(run.portal)
        if run.portal is not PortalKind.GREENHOUSE:
            raise SupervisedPortalPolicyError("Reviewed Greenhouse actions accept GREENHOUSE only")
        try:
            resumed = self._browser.resume(run.browser_session_id)
            observation = resumed.observation
            if observation is None or observation.page_fingerprint != run.page_fingerprint:
                raise SupervisedPortalStateError(
                    "Greenhouse page changed after review; capture and review again"
                )
            self._require_allowed_observation(run.allowed_origins, observation.origin)
            assessment = self._greenhouse_forms.assess(observation)
            if assessment.review_fingerprint != form_review_fingerprint:
                raise SupervisedPortalStateError(
                    "Greenhouse form review changed; capture and review again"
                )
            contracts = [
                item
                for item in assessment.controls
                if item.control_key == control_key and item.action is expected_action
            ]
            observed = [item for item in observation.controls if item.control_key == control_key]
            if len(contracts) != 1 or len(observed) != 1 or observed[0].locator is None:
                raise SupervisedPortalPolicyError(
                    "The reviewed Greenhouse control is missing, ambiguous, or unlocatable"
                )
            if expected_action is GreenhouseFormAction.REVIEW_NAVIGATION and (
                not assessment.ready_to_advance or assessment.navigation_control_key != control_key
            ):
                raise SupervisedPortalStateError(
                    "Required Greenhouse controls are not ready for reviewed navigation"
                )
            return run, observation, observed[0]
        except Exception:
            self._takeover_if_active(run.browser_session_id)
            raise

    def _finish_greenhouse_action(
        self,
        run: SupervisedPortalRunSnapshot,
        result: BrowserActionResult,
        postcondition: GreenhousePostconditionEvidence,
    ) -> SupervisedPortalRunSnapshot:
        after = result.observation
        try:
            self._require_allowed_observation(run.allowed_origins, after.origin)
            allowed_origin = True
        except SupervisedPortalPolicyError:
            allowed_origin = False
        match, state, disposition, reasons = self._classify(run.portal, after)
        verified = result.verified and postcondition.verified and allowed_origin
        if not verified:
            state = SupervisedPortalRunState.INTERVENTION_REQUIRED
            disposition = SupervisedPortalDisposition.MANUAL_INTERVENTION_REQUIRED
            reasons = [PortalInterventionReason.SITE_CHANGED]
        updated = run.model_copy(
            update={
                "state": state,
                "current_url": after.url,
                "page_fingerprint": after.page_fingerprint,
                "current_match": match,
                "disposition": disposition,
                "intervention_reasons": reasons,
                "updated_at": datetime.now(UTC),
            }
        )
        self._repository.save(updated)
        self._record_evidence(
            updated,
            before=run.page_fingerprint,
            after=after.page_fingerprint,
            action_kind=result.action.kind,
            verified=verified,
            postcondition=postcondition,
        )
        self._takeover_if_active(run.browser_session_id)
        return self._with_runtime_observation(self.get(run.id), after)

    def _takeover_if_active(self, session_id: str) -> None:
        if self._browser.get_session(session_id).state is BrowserSessionState.ACTIVE:
            self._browser.takeover(session_id)

    def list_runs(self) -> list[SupervisedPortalRunSnapshot]:
        return [self.get(run.id) for run in self._repository.list_runs()]

    def _active(self, run_id: str) -> SupervisedPortalRunSnapshot:
        run = self.get(run_id)
        if run.state in {
            SupervisedPortalRunState.SUBMISSION_CONFIRMED,
            SupervisedPortalRunState.STOPPED,
        }:
            raise SupervisedPortalStateError(f"Supervised portal run is {run.state}")
        return run

    def _require_portal_policy(self, portal: PortalKind) -> None:
        if not self._enabled:
            raise SupervisedPortalPolicyError("Supervised portal execution is disabled")
        if portal is PortalKind.REFERENCE_ATS:
            raise SupervisedPortalPolicyError(
                "REFERENCE_ATS uses the dedicated deterministic adapter"
            )
        if portal not in self._allowed_portals:
            raise SupervisedPortalPolicyError(
                f"{portal.value} is not in the supervised portal allowlist"
            )

    def _classify(
        self, portal: PortalKind, observation: BrowserObservation
    ) -> tuple[
        PortalPageMatch | None,
        SupervisedPortalRunState,
        SupervisedPortalDisposition,
        list[PortalInterventionReason],
    ]:
        try:
            labels = [
                str(value)
                for control in observation.controls
                for value in (control.label, control.text)
                if value
            ]
            page_type = observation.page_type if observation.page_type != "UNKNOWN" else None
            try:
                match = native_observation_match(portal, observation)
                if match is None:
                    match = self._catalog.identify(
                        url=observation.url,
                        page_type=page_type,
                        visible_text=observation.visible_text,
                        control_labels=labels,
                        page_fingerprint=observation.page_fingerprint,
                    )
            except PortalCatalogError:
                if page_type is None:
                    raise
                match = self._catalog.identify(
                    url=observation.url,
                    page_type=None,
                    visible_text=observation.visible_text,
                    control_labels=labels,
                    page_fingerprint=observation.page_fingerprint,
                )
            if match.portal is not portal:
                raise PortalCatalogError("Observed portal does not match the supervised run")
        except PortalCatalogError:
            return (
                None,
                SupervisedPortalRunState.INTERVENTION_REQUIRED,
                SupervisedPortalDisposition.MANUAL_INTERVENTION_REQUIRED,
                [PortalInterventionReason.SITE_CHANGED],
            )
        intervention = _INTERVENTION_CAPABILITIES.get(match.capability)
        if intervention is not None:
            return (
                match,
                SupervisedPortalRunState.INTERVENTION_REQUIRED,
                SupervisedPortalDisposition.MANUAL_INTERVENTION_REQUIRED,
                [intervention],
            )
        if match.requires_user_intervention and match.capability is not PortalCapability.SUBMISSION:
            reason = (
                PortalInterventionReason.LEGAL_ATTESTATION
                if any(control.legal_attestation for control in observation.controls)
                else PortalInterventionReason.SITE_CHANGED
            )
            return (
                match,
                SupervisedPortalRunState.INTERVENTION_REQUIRED,
                SupervisedPortalDisposition.MANUAL_INTERVENTION_REQUIRED,
                [reason],
            )
        if match.capability is PortalCapability.SUBMISSION:
            return (
                match,
                SupervisedPortalRunState.READY_TO_SUBMIT,
                SupervisedPortalDisposition.FINAL_CONFIRMATION_REQUIRED,
                [PortalInterventionReason.FINAL_SUBMISSION],
            )
        if match.capability is PortalCapability.CONFIRMATION:
            identifier = confirmation_identifier(observation.visible_text)
            verified = self._catalog.verify_confirmation(
                portal,
                page_type=match.page_type,
                visible_text=observation.visible_text,
                confirmation_identifier=identifier,
            )
            if verified:
                return (
                    match,
                    SupervisedPortalRunState.SUBMISSION_CONFIRMED,
                    SupervisedPortalDisposition.CONFIRMATION_VERIFIED,
                    [],
                )
            return (
                match,
                SupervisedPortalRunState.SUBMISSION_UNCERTAIN,
                SupervisedPortalDisposition.CONFIRMATION_UNCERTAIN,
                [PortalInterventionReason.USER_TAKEOVER],
            )
        return (
            match,
            SupervisedPortalRunState.AWAITING_USER,
            SupervisedPortalDisposition.USER_ACTION_REQUIRED,
            [PortalInterventionReason.USER_TAKEOVER],
        )

    @staticmethod
    def _submission_action(
        controls: Iterable[BrowserObservedControl],
        *,
        exact_control_key: str | None = None,
    ) -> BrowserAction:
        observed_controls = list(controls)
        if exact_control_key is not None:
            exact = [
                control
                for control in observed_controls
                if control.control_key == exact_control_key and control.locator is not None
            ]
            if len(exact) != 1:
                raise SupervisedPortalPolicyError(
                    "Final submission requires the exact reviewed submit control"
                )
            return BrowserAction(
                kind=BrowserActionKind.CLICK,
                locator=exact[0].locator,
                preconditions=[
                    BrowserVerification(
                        kind=VerificationKind.LOCATOR_VISIBLE,
                        locator=exact[0].locator,
                    )
                ],
                intended_result="Submit the exact reviewed application",
                permission=BrowserPermission.ELEVATED,
                confirmation=ConfirmationState.CONFIRMED,
            )
        candidates: list[str] = []
        for control in observed_controls:
            tag = control.tag.casefold()
            control_type = control.input_type.casefold()
            if tag != "button" and control_type != "submit":
                continue
            label = next(
                (
                    value.strip()
                    for value in (control.label, control.text, control.field_name)
                    if value.strip()
                ),
                "",
            )
            if label and _SUBMIT_PATTERN.search(label):
                candidates.append(label)
        unique = sorted(set(candidates))
        if len(unique) != 1:
            raise SupervisedPortalPolicyError(
                "Final submission requires exactly one unambiguous submit control"
            )
        return BrowserAction(
            kind=BrowserActionKind.CLICK,
            locator=SemanticLocator(
                strategy=LocatorStrategy.ROLE,
                value="button",
                name=unique[0],
                exact=True,
            ),
            intended_result="Submit the exact reviewed application",
            permission=BrowserPermission.ELEVATED,
            confirmation=ConfirmationState.CONFIRMED,
        )

    @staticmethod
    def _require_allowed_observation(allowed_origins: list[str], origin: str) -> None:
        if _origin(origin) not in allowed_origins:
            raise SupervisedPortalPolicyError(
                "Observed page escaped the supervised session origin allowlist"
            )

    def _record_evidence(
        self,
        run: SupervisedPortalRunSnapshot,
        *,
        before: str,
        after: str,
        action_kind: BrowserActionKind | None,
        verified: bool,
        postcondition: GreenhousePostconditionEvidence | None = None,
    ) -> None:
        sequence = self._repository.next_sequence(run.id)
        fingerprint_payload = {
            "run_id": run.id,
            "sequence": sequence,
            "disposition": run.disposition.value,
            "capability": (
                run.current_match.capability.value if run.current_match is not None else None
            ),
            "page_type": run.current_match.page_type if run.current_match else "UNKNOWN",
            "before": before,
            "after": after,
            "action_kind": action_kind.value if action_kind is not None else None,
            "verified": verified,
            "reasons": [value.value for value in run.intervention_reasons],
            "postcondition_kind": postcondition.kind.value if postcondition else None,
            "postcondition_evidence_fingerprint": (
                postcondition.evidence_fingerprint if postcondition else None
            ),
        }
        action_fingerprint = hashlib.sha256(
            json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        self._repository.add_evidence(
            SupervisedPortalStepEvidence(
                id=str(uuid4()),
                run_id=run.id,
                sequence=sequence,
                disposition=run.disposition,
                capability=(
                    run.current_match.capability if run.current_match is not None else None
                ),
                page_type=run.current_match.page_type if run.current_match else "UNKNOWN",
                before_fingerprint=before,
                after_fingerprint=after,
                action_kind=action_kind,
                action_fingerprint=action_fingerprint,
                verified=verified,
                intervention_reasons=run.intervention_reasons,
                created_at=datetime.now(UTC),
            )
        )
