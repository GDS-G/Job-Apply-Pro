from __future__ import annotations

import hashlib
import hmac
import json
import mimetypes
import secrets
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from urllib.parse import urljoin, urlsplit, urlunsplit

from playwright.sync_api import (
    BrowserContext,
    Locator,
    Page,
    Playwright,
    Route,
    sync_playwright,
)
from playwright.sync_api import (
    TimeoutError as PlaywrightTimeoutError,
)

from job_apply_pro.browser.native_application_operations import (
    NativeNavigationProof,
    NativeUploadProof,
    verify_navigation,
)
from job_apply_pro.browser.opaque_targets import OpaqueTargetError, OpaqueTargetStore
from job_apply_pro.browser.operation_permits import (
    OperationPermitError,
    WorkerOperationScope,
    prove_worker_scope,
)
from job_apply_pro.browser.structured_jobs import parse_structured_job_postings
from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserActionDisposition,
    BrowserActionKind,
    BrowserAuthorityContext,
    BrowserHeading,
    BrowserObservation,
    BrowserObservedControl,
    BrowserPrivateContext,
    BrowserTab,
    BrowserVerification,
    LocatorStrategy,
    SemanticLocator,
    VerificationKind,
)
from job_apply_pro.domain.provider_setup import ProviderSetupScope, is_provider_setup
from job_apply_pro.domain.search_execution import SearchSessionScope, is_search_workflow


def _origin(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return ""
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{parsed.hostname.lower()}{port}"


def _bounded(values: list[str], *, count: int = 50, length: int = 500) -> list[str]:
    return [value[:length] for value in values[-count:]]


@dataclass(repr=False)
class WorkerSession:
    session_id: str
    workflow_id: str
    engine: str
    profile_dir: Path
    artifact_dir: Path
    start_url: str
    current_url: str
    allowed_origins: set[str]
    headless: bool
    context: BrowserContext
    active_page: Page
    observation_sequence: int = 0
    console_errors: list[str] = field(default_factory=list)
    network_failures: list[str] = field(default_factory=list)
    modals: list[str] = field(default_factory=list)
    uploads: list[str] = field(default_factory=list)
    downloads: list[str] = field(default_factory=list)
    previous_action: str | None = None
    trace_path: str | None = None
    private_navigation: bool = False
    browser_context_id: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    target_fingerprint: str = ""
    latest_observation: BrowserObservation | None = None


BROWSER_LAUNCH_TIMEOUT_MS = 30_000


class BrowserStartupError(RuntimeError):
    """Static startup category safe to return over the worker/API boundary."""


class BrowserWorker:
    def __init__(self) -> None:
        # Start Playwright inside a request so initialization failures receive
        # a controlled JSON response and leave a sanitized phase receipt.
        self._playwright: Playwright | None = None
        self._sessions: dict[str, WorkerSession] = {}
        self._startup_phase = "PREPARING"
        self._targets = OpaqueTargetStore()
        self._context_key = secrets.token_bytes(32)
        self._consumed_operations: dict[str, float] = {}

    def close(self) -> None:
        for session_id in list(self._sessions):
            self.stop_session(session_id)
        if self._playwright is not None:
            self._playwright.stop()
            self._playwright = None

    def _report_startup(
        self,
        data: dict[str, Any],
        phase: str,
        *,
        outcome: str = "STARTING",
        error: Exception | None = None,
    ) -> str | None:
        self._startup_phase = phase
        error_code: str | None = None
        if error is not None:
            if isinstance(error, PlaywrightTimeoutError):
                error_code = "BROWSER_STARTUP_TIMEOUT"
            elif isinstance(error, OSError):
                error_code = "BROWSER_STARTUP_OS_ERROR"
            else:
                error_code = "BROWSER_STARTUP_ERROR"
        # Fixed enums only: never persist exception text, URLs, profile paths,
        # page content, candidate information, environment values or tokens.
        receipt = {
            "schema_version": 1,
            "phase": phase,
            "outcome": outcome,
            "error_code": error_code,
        }
        try:
            artifact_dir = Path(str(data["artifact_dir"])).resolve()
            artifact_dir.mkdir(parents=True, exist_ok=True)
            (artifact_dir / "startup-diagnostics.json").write_text(
                json.dumps(receipt, separators=(",", ":")), encoding="utf-8"
            )
        except OSError:
            # Diagnostics are best effort and must not replace the real result.
            pass
        return error_code

    def _launch(self, data: dict[str, Any]) -> WorkerSession:
        engine = str(data["engine"])
        self._report_startup(data, "PLAYWRIGHT_STARTING")
        if self._playwright is None:
            self._playwright = sync_playwright().start()
        browser_type = self._playwright.chromium
        channel = None if engine == "chromium" else engine
        profile_dir = Path(str(data["profile_dir"])).resolve()
        artifact_dir = Path(str(data["artifact_dir"])).resolve()
        profile_dir.mkdir(parents=True, exist_ok=True)
        artifact_dir.mkdir(parents=True, exist_ok=True)
        self._report_startup(data, "BROWSER_LAUNCHING")
        context = browser_type.launch_persistent_context(
            str(profile_dir),
            channel=channel,
            headless=bool(data["headless"]),
            accept_downloads=not bool(data.get("private_navigation"))
            and not is_search_workflow(str(data["workflow_id"]))
            and not is_provider_setup(str(data["workflow_id"])),
            service_workers="block",
            downloads_path=str(artifact_dir / "downloads"),
            viewport={"width": 1440, "height": 960},
            timeout=BROWSER_LAUNCH_TIMEOUT_MS,
        )
        self._report_startup(data, "CONTEXT_INITIALIZING")
        private_navigation = bool(data.get("private_navigation"))
        if (
            not private_navigation
            and not is_search_workflow(str(data["workflow_id"]))
            and not is_provider_setup(str(data["workflow_id"]))
        ):
            context.tracing.start(screenshots=True, snapshots=True, sources=False)
        page = context.pages[0] if context.pages else context.new_page()
        session = WorkerSession(
            session_id=str(data["session_id"]),
            workflow_id=str(data["workflow_id"]),
            engine=engine,
            profile_dir=profile_dir,
            artifact_dir=artifact_dir,
            start_url=str(data["start_url"]),
            current_url=str(data["current_url"]),
            allowed_origins=set(data["allowed_origins"]),
            headless=bool(data["headless"]),
            context=context,
            active_page=page,
            private_navigation=private_navigation,
            target_fingerprint=str(data.get("target_fingerprint", "")),
        )
        self._sessions[session.session_id] = session
        if is_provider_setup(session.workflow_id):
            context.route("**/*", lambda route: self._provider_route(session, route))
            context.route_web_socket("**/*", lambda socket: socket.close())
        if is_search_workflow(session.workflow_id):
            context.route("**/*", lambda route: self._search_route(session, route))
        if private_navigation:
            context.route("**/*", lambda route: self._private_route(session, route))
            context.route_web_socket("**/*", lambda socket: socket.close())
        for existing_page in context.pages:
            self._attach_page(session, existing_page)
        context.on("page", lambda new_page: self._attach_page(session, new_page))
        self._report_startup(data, "NAVIGATING")
        self._navigate(session, session.current_url)
        return session

    def start_session(self, data: dict[str, Any]) -> dict[str, object]:
        if is_search_workflow(str(data["workflow_id"])) or is_provider_setup(
            str(data["workflow_id"])
        ):
            raise PermissionError("SEARCH_ADMISSION_REQUIRED")
        return self._start_session(data)

    def start_provider_setup(self, data: dict[str, Any]) -> dict[str, object]:
        scope = ProviderSetupScope.model_validate(data.get("provider_scope"))
        if (
            str(data["session_id"]) != str(scope.browser_session_id)
            or str(data["workflow_id"]) != scope.workflow_id
            or str(data["engine"]) != "chromium"
            or Path(str(data["profile_dir"])).name != scope.profile_name
            or set(data["allowed_origins"]) != set(scope.allowed_origins)
            or str(data["start_url"]) != scope.start_url
            or str(data["current_url"]) != scope.start_url
            or bool(data["headless"])
            or bool(data.get("private_navigation"))
        ):
            raise PermissionError("PROVIDER_SETUP_ADMISSION_REQUIRED")
        return self._start_session(data)

    def stop_provider_setup(self, data: dict[str, Any]) -> dict[str, object]:
        scope = ProviderSetupScope.model_validate(data.get("provider_scope"))
        session = self._sessions.get(str(scope.browser_session_id))
        if session is None:
            # An explicit close can release a failed pre-launch or prior-runtime
            # receipt. Chromium's exclusive profile lock still fences orphan processes.
            return {"trace_path": None}
        if (
            session.workflow_id != scope.workflow_id
            or session.profile_dir.name != scope.profile_name
        ):
            raise PermissionError("PROVIDER_SETUP_ADMISSION_REQUIRED")
        return self.stop_session(session.session_id)

    def _provider_route(self, session: WorkerSession, route: Route) -> None:
        # Manual auth POSTs are allowed only on reviewed provider origins. We never
        # read request bodies, fetch auth requests ourselves, or capture credentials.
        request = route.request
        # Static public assets may come from provider CDNs. Cross-origin auth,
        # fetch/XHR, frames, POSTs, beacons and document navigation remain blocked.
        public_asset = (
            request.method == "GET"
            and not request.is_navigation_request()
            and request.resource_type in {"stylesheet", "script", "image", "font", "media"}
            and urlsplit(request.url).scheme == "https"
        )
        if _origin(request.url) not in session.allowed_origins and not public_asset:
            route.abort("blockedbyclient")
            return
        try:
            response = route.fetch(max_redirects=0, max_retries=0)
            location = response.headers.get("location")
            if (
                location
                and 300 <= response.status < 400
                and _origin(urljoin(request.url, location)) not in session.allowed_origins
                and not (
                    public_asset and urlsplit(urljoin(request.url, location)).scheme == "https"
                )
            ):
                route.abort("blockedbyclient")
                return
            route.fulfill(response=response)
        except Exception:
            route.abort("failed")

    def _provider_observation(self, session: WorkerSession) -> BrowserObservation:
        # This is a static lifecycle receipt, not a page or account observation.
        # Never inspect live URLs, DOM, cookies, text, screenshots or account identity.
        session.observation_sequence += 1
        return BrowserObservation(
            sequence=session.observation_sequence,
            url=session.start_url,
            origin=_origin(session.start_url),
            title="Manual provider sign-in",
            page_type="MANUAL_PROVIDER_SIGN_IN",
            page_fingerprint="manual-provider-sign-in",
            tabs=[],
            accessibility_snapshot="",
            visible_text="",
            controls=[],
            validation_errors=[],
            modals=[],
            console_errors=[],
            network_failures=[],
            upload_status=[],
            download_status=[],
            screenshot_path="",
            observed_at=datetime.now(UTC),
        )

    def start_search_session(self, data: dict[str, Any]) -> dict[str, object]:
        scope = SearchSessionScope.model_validate(data.get("search_scope"))
        binding = scope.account.binding
        if (
            str(data["session_id"]) != str(scope.browser_session_id)
            or str(data["workflow_id"]) != scope.workflow_id
            or str(data["engine"]) != binding.browser_engine.value
            or Path(str(data["profile_dir"])).name != binding.browser_profile_name
            or set(data["allowed_origins"]) != set(binding.allowed_origins)
            or str(data["start_url"]) != scope.policy.policy.saved_search_url
            or str(data["current_url"]) != scope.policy.policy.saved_search_url
            or bool(data["headless"])
            or bool(data.get("private_navigation"))
        ):
            raise PermissionError("SEARCH_ADMISSION_REQUIRED")
        return self._start_session(data)

    def _search_route(self, session: WorkerSession, route: Route) -> None:
        # Ordinary page resources may load. Document navigation and redirects
        # can visit only the exact reviewed saved URL, never a reconstructed link.
        request = route.request
        if not request.is_navigation_request():
            route.continue_()
            return
        if request.method != "GET" or request.url != session.start_url:
            route.abort("blockedbyclient")
            return
        try:
            response = route.fetch(max_redirects=0)
            location = response.headers.get("location")
            if (
                location
                and 300 <= response.status < 400
                and urljoin(request.url, location) != session.start_url
            ):
                route.abort("blockedbyclient")
                return
            route.fulfill(response=response)
        except Exception:
            route.abort("failed")

    def _start_session(self, data: dict[str, Any]) -> dict[str, object]:
        session_id = str(data["session_id"])
        if session_id in self._sessions:
            raise ValueError(f"Browser session {session_id} is already running")
        self._startup_phase = "PREPARING"
        try:
            session = self._launch(data)
            self._report_startup(data, "OBSERVING")
            result = self._observe(session).model_dump(mode="json")
        except Exception as error:
            error_code = self._report_startup(
                data, self._startup_phase, outcome="FAILED", error=error
            )
            raise BrowserStartupError(error_code or "BROWSER_STARTUP_ERROR") from None
        self._report_startup(data, "COMPLETE", outcome="ACTIVE")
        return result

    def _private_route(self, session: WorkerSession, route: Route) -> None:
        """Check redirect Location before the browser can contact its recipient."""
        request = route.request
        if _origin(request.url) not in session.allowed_origins:
            route.abort("blockedbyclient")
            return
        try:
            response = route.fetch(max_redirects=0)
            location = response.headers.get("location")
            if location and 300 <= response.status < 400:
                target = urljoin(request.url, location)
                if _origin(target) not in session.allowed_origins:
                    route.abort("blockedbyclient")
                    return
            route.fulfill(response=response)
        except Exception:
            route.abort("failed")

    def start_target_session(self, data: dict[str, Any]) -> dict[str, object]:
        """Internal primitive. API admission must be durable before this call."""
        source = self._require(str(data["source_session_id"]))
        before = source.latest_observation
        reference = str(data["target_reference"])
        if (
            before is None
            or source.private_navigation
            or before.sequence != int(data["source_sequence"])
            or before.page_fingerprint != str(data["source_page_fingerprint"])
        ):
            raise OpaqueTargetError("SOURCE_OBSERVATION_STALE")
        matches = [
            control
            for control in before.controls
            if control.observed_target is not None
            and control.observed_target.reference == reference
        ]
        if len(matches) != 1 or matches[0].locator is None:
            raise OpaqueTargetError("TARGET_REFERENCE_UNAVAILABLE")
        locator = self._locator(source.active_page, matches[0].locator)
        if locator.count() != 1:
            raise OpaqueTargetError("TARGET_CONTROL_NO_LONGER_UNIQUE")
        live = self._observe(source, publish_targets=False)
        # Re-read the exact locator after the full live observation. Its raw href
        # is checked even when query-only changes leave the page hash unchanged.
        raw_href = locator.evaluate(
            "el => el.tagName === 'A' && !el.hasAttribute('download') ? el.href : ''"
        )
        private_url = self._targets.consume(
            reference=reference,
            session_id=source.session_id,
            source_sequence=before.sequence,
            source_page_fingerprint=before.page_fingerprint,
            approved_origin=str(data["approved_origin"]),
            live_observation=live,
            live_href=str(raw_href),
        )
        if (
            str(data["session_id"]) == source.session_id
            or Path(str(data["profile_dir"])).resolve() == source.profile_dir
        ):
            raise OpaqueTargetError("TARGET_REQUIRES_NEW_ISOLATED_PROFILE")
        profile_path = Path(str(data["profile_dir"])).resolve()
        if profile_path.exists() and any(profile_path.iterdir()):
            raise OpaqueTargetError("TARGET_PROFILE_MUST_BE_UNUSED")
        target = dict(data)
        assert matches[0].observed_target is not None
        target["target_fingerprint"] = matches[0].observed_target.fingerprint
        target.update(
            start_url=private_url,
            current_url=private_url,
            allowed_origins=[str(data["approved_origin"])],
            private_navigation=True,
        )
        # The source's origin set and profile are never changed.
        return self.start_session(target)

    def observe(self, session_id: str) -> dict[str, object]:
        return self._observe(self._require(session_id)).model_dump(mode="json")

    def execute(self, session_id: str, action_data: dict[str, Any]) -> dict[str, object]:
        session = self._require(session_id)
        action = BrowserAction.model_validate(action_data)
        return self._execute(session, action)

    def execute_permitted(
        self, session_id: str, action_data: dict[str, Any], scope_data: dict[str, Any]
    ) -> dict[str, object]:
        session = self._require(session_id)
        action = BrowserAction.model_validate(action_data)
        proof = WorkerOperationScope.model_validate(scope_data)
        self._consumed_operations = {
            key: expiry for key, expiry in self._consumed_operations.items() if expiry > time.time()
        }
        reused = proof.nonce in self._consumed_operations
        self._consumed_operations[proof.nonce] = proof.expires_at
        observed = self._observe(session, publish_targets=False)
        try:
            if reused:
                raise OperationPermitError("Operation was already consumed")
            prove_worker_scope(
                proof,
                action,
                observed,
                session_id=session_id,
                workflow_id=session.workflow_id,
                engine=session.engine,
                profile_name=session.profile_dir.name,
                allowed_origins=session.allowed_origins,
                private=session.private_navigation,
            )
        except OperationPermitError:
            return {
                "disposition": BrowserActionDisposition.NOT_APPLIED.value,
                "verified": False,
                "attempts": 1,
                "observation": observed.model_dump(mode="json"),
                "error_code": "PRECONDITION_FAILED",
            }
        return self._execute(session, action, operation_scope=proof)

    def _execute(
        self,
        session: WorkerSession,
        action: BrowserAction,
        *,
        operation_scope: WorkerOperationScope | None = None,
    ) -> dict[str, object]:
        if is_search_workflow(session.workflow_id) or is_provider_setup(session.workflow_id):
            raise PermissionError("SEARCH_CAPTURE_ONLY")
        if (
            session.private_navigation
            and operation_scope is None
            and action.kind
            not in {
                BrowserActionKind.WAIT_FOR,
                BrowserActionKind.SCREENSHOT,
            }
        ):
            raise PermissionError("DESTINATION_BINDING_REQUIRED")
        final_or_launch = action.verification.kind in {
            VerificationKind.APPLICATION_SUBMITTED,
            VerificationKind.APPLICATION_STARTED,
        }
        if final_or_launch and operation_scope is None:
            raise PermissionError("EXACT_OPERATION_AUTHORITY_REQUIRED")
        before = self._observe(session, publish_targets=False) if final_or_launch else None
        if before is not None and operation_scope is not None:
            prove_worker_scope(
                operation_scope,
                action,
                before,
                session_id=session.session_id,
                workflow_id=session.workflow_id,
                engine=session.engine,
                profile_name=session.profile_dir.name,
                allowed_origins=session.allowed_origins,
                private=session.private_navigation,
            )
        for precondition in action.preconditions:
            try:
                satisfied = self._verify(session, precondition)
            except Exception:
                # A lost/failed proof cannot authorize another mutation attempt.
                return self._uncertain_result(session, "PRECONDITION_PROOF_UNAVAILABLE")
            if not satisfied:
                return {
                    "disposition": BrowserActionDisposition.NOT_APPLIED.value,
                    "verified": False,
                    "attempts": 1,
                    "observation": self._observe(session).model_dump(mode="json"),
                    "error_code": "PRECONDITION_FAILED",
                }

        try:
            # From this line onward, any failure or missing response is ambiguous.
            self._perform(session, action)
            self._assert_allowed(session, session.active_page.url)
            observation = self._observe(session)
            if final_or_launch:
                if action.verification.kind is VerificationKind.APPLICATION_STARTED:
                    from job_apply_pro.browser.native_board_launch import verify_application_started

                    assert before is not None
                    verified = verify_application_started(before, observation, action.verification)
                else:
                    from job_apply_pro.browser.native_final_submission import (
                        NativeFinalProof,
                        submission_evidence,
                    )

                    verified = bool(
                        submission_evidence(
                            NativeFinalProof.model_validate_json(action.verification.value or ""),
                            observation,
                        )
                    )
            else:
                verified = self._verify(session, action.verification)
            if not verified:
                return self._uncertain_result(session, "POSTCONDITION_UNVERIFIED")
            return {
                "disposition": BrowserActionDisposition.CONFIRMED.value,
                "verified": True,
                "attempts": 1,
                "observation": observation.model_dump(mode="json"),
                "error_code": None,
            }
        except Exception:  # worker boundary emits only static privacy-safe codes
            return self._uncertain_result(session, "ACTION_EXECUTION_UNCERTAIN")

    def verify_postcondition(
        self, session_id: str, verification_data: dict[str, Any]
    ) -> dict[str, object]:
        """Recheck one deterministic field postcondition without performing an action."""

        session = self._require(session_id)
        if is_provider_setup(session.workflow_id):
            raise PermissionError("PROVIDER_SETUP_MANUAL_ONLY")
        rule = BrowserVerification.model_validate(verification_data)
        if rule.kind not in {
            VerificationKind.VALUE_EQUALS,
            VerificationKind.SELECTED_LABEL_EQUALS,
            VerificationKind.CHECKED_EQUALS,
        }:
            raise ValueError("Only deterministic field postconditions may be reconciled")
        try:
            verified = self._verify(session, rule)
        except Exception:
            verified = False
        return {
            "verified": verified,
            "observation": self._observe(session).model_dump(mode="json"),
            "error_code": None if verified else "POSTCONDITION_NOT_OBSERVED",
        }

    def _uncertain_result(self, session: WorkerSession, error_code: str) -> dict[str, object]:
        return {
            "disposition": BrowserActionDisposition.UNCERTAIN.value,
            "verified": False,
            "attempts": 1,
            "observation": self._observe(session).model_dump(mode="json"),
            "error_code": error_code,
        }

    def restart_session(self, session_id: str) -> dict[str, object]:
        return self._observe(self._restart_session(self._require(session_id))).model_dump(
            mode="json"
        )

    def _restart_session(self, session: WorkerSession) -> WorkerSession:
        if is_search_workflow(session.workflow_id) or is_provider_setup(session.workflow_id):
            raise PermissionError("SEARCH_REQUIRES_FRESH_REVIEW")
        if session.private_navigation:
            raise PermissionError("PRIVATE_TARGET_REQUIRES_FRESH_ADMISSION")
        session_id = session.session_id
        data = {
            "session_id": session.session_id,
            "workflow_id": session.workflow_id,
            "engine": session.engine,
            "profile_dir": str(session.profile_dir),
            "artifact_dir": str(session.artifact_dir),
            "start_url": session.start_url,
            "current_url": session.active_page.url or session.current_url,
            "allowed_origins": sorted(session.allowed_origins),
            "headless": session.headless,
        }
        self._close_context(session)
        del self._sessions[session_id]
        return self._launch(data)

    def stop_session(self, session_id: str) -> dict[str, object]:
        session = self._require(session_id)
        trace_path = self._close_context(session)
        del self._sessions[session_id]
        self._targets.discard_session(session_id)
        return {"trace_path": trace_path}

    def _close_context(self, session: WorkerSession) -> str | None:
        if (
            session.private_navigation
            or is_search_workflow(session.workflow_id)
            or is_provider_setup(session.workflow_id)
        ):
            session.context.close()
            return None
        trace_path = session.artifact_dir / f"trace-{int(time.time() * 1000)}.zip"
        try:
            session.context.tracing.stop(path=str(trace_path))
            session.trace_path = str(trace_path)
        finally:
            session.context.close()
        return str(trace_path)

    def _require(self, session_id: str) -> WorkerSession:
        session = self._sessions.get(session_id)
        if session is None:
            raise LookupError(f"Browser session {session_id} is not running")
        return session

    def _attach_page(self, session: WorkerSession, page: Page) -> None:
        if is_provider_setup(session.workflow_id):
            page.on("dialog", lambda dialog: dialog.dismiss())
            return
        if session.private_navigation:
            page.on("dialog", lambda dialog: dialog.dismiss())
            return
        page.on(
            "console",
            lambda message: (
                session.console_errors.append(message.text) if message.type == "error" else None
            ),
        )
        page.on(
            "requestfailed",
            lambda request: session.network_failures.append(
                f"{request.method} {request.url}: {request.failure or 'failed'}"
            ),
        )
        page.on(
            "response",
            lambda response: (
                session.network_failures.append(f"HTTP {response.status} {response.url}")
                if response.status >= 400
                else None
            ),
        )
        page.on("dialog", lambda dialog: self._handle_dialog(session, dialog))
        page.on(
            "download",
            lambda download: session.downloads.append(download.suggested_filename),
        )

    def _handle_dialog(self, session: WorkerSession, dialog: Any) -> None:
        session.modals.append(f"{dialog.type}: {dialog.message}")
        dialog.dismiss()

    def _assert_allowed(self, session: WorkerSession, url: str) -> None:
        origin = _origin(url)
        if not origin or origin not in session.allowed_origins:
            raise PermissionError(f"Navigation to origin {origin or 'unknown'} is not allowed")

    def _navigate(self, session: WorkerSession, url: str) -> None:
        if is_search_workflow(session.workflow_id) and url != session.start_url:
            raise PermissionError("SEARCH_CAPTURE_ONLY")
        self._assert_allowed(session, url)
        session.active_page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        self._assert_allowed(session, session.active_page.url)
        session.current_url = session.active_page.url

    def _locator(self, page: Page, spec: SemanticLocator) -> Locator:
        if spec.strategy is LocatorStrategy.ROLE:
            return page.get_by_role(cast(Any, spec.value), name=spec.name, exact=spec.exact)
        if spec.strategy is LocatorStrategy.LABEL:
            return page.get_by_label(spec.value, exact=spec.exact)
        if spec.strategy is LocatorStrategy.TEXT:
            return page.get_by_text(spec.value, exact=spec.exact)
        if spec.strategy is LocatorStrategy.TEST_ID:
            return page.get_by_test_id(spec.value)
        if spec.strategy is LocatorStrategy.XPATH:
            return page.locator(f"xpath={spec.value}")
        if spec.strategy is LocatorStrategy.ACCESSIBILITY:
            return page.locator(f"[aria-label={json.dumps(spec.value)}]")
        if spec.strategy is LocatorStrategy.CSS:
            return page.locator(spec.value)
        raise ValueError(f"Locator strategy {spec.strategy} requires coordinates")

    def _perform(self, session: WorkerSession, action: BrowserAction) -> None:
        if is_provider_setup(session.workflow_id):
            raise PermissionError("PROVIDER_SETUP_MANUAL_ONLY")
        page = session.active_page
        timeout = action.timeout_ms
        if action.kind is BrowserActionKind.NAVIGATE:
            if action.url is None:
                raise ValueError("NAVIGATE requires url")
            self._navigate(session, str(action.url))
        elif action.kind is BrowserActionKind.SCREENSHOT:
            pass
        elif action.coordinates is not None:
            if action.kind is not BrowserActionKind.CLICK:
                raise ValueError("Coordinates are supported only for CLICK")
            page.mouse.click(action.coordinates.x, action.coordinates.y)
        else:
            if action.locator is None:
                raise ValueError(f"{action.kind} requires a semantic locator")
            locator = self._locator(page, action.locator)
            if action.kind is BrowserActionKind.CLICK:
                locator.click(timeout=timeout)
                if (
                    action.verification.kind is VerificationKind.URL_CONTAINS
                    and action.verification.value
                ):
                    expected = action.verification.value
                    page.wait_for_url(lambda url: expected in url, timeout=timeout)
            elif action.kind is BrowserActionKind.FILL:
                locator.fill(action.value or "", timeout=timeout)
            elif action.kind is BrowserActionKind.SELECT:
                if action.value is None:
                    raise ValueError("SELECT requires value")
                locator.select_option(action.value, timeout=timeout)
            elif action.kind is BrowserActionKind.SELECT_LABEL:
                if action.value is None:
                    raise ValueError("SELECT_LABEL requires a visible label")
                locator.select_option(label=action.value, timeout=timeout)
            elif action.kind is BrowserActionKind.CHOOSE_CONTROLLED_OPTION:
                if action.value is None:
                    raise ValueError("CHOOSE_CONTROLLED_OPTION requires a visible label")
                if locator.count() != 1:
                    raise ValueError("Controlled option action requires one exact combobox")
                tag = locator.evaluate("element => element.tagName.toLowerCase()")
                contenteditable = bool(locator.evaluate("element => element.isContentEditable"))
                if not (
                    (tag == "input" or (tag in {"div", "span"} and contenteditable))
                    and (locator.get_attribute("role") or "").casefold() == "combobox"
                    and (locator.get_attribute("aria-haspopup") or "").casefold() == "listbox"
                ):
                    raise ValueError(
                        "Controlled option action requires an input or contenteditable combobox"
                    )
                if not locator.is_visible() or not locator.is_enabled():
                    raise ValueError("Controlled option action requires a visible enabled combobox")
                if (locator.get_attribute("aria-expanded") or "").casefold() != "true":
                    raise ValueError(
                        "Controlled option action requires a currently expanded combobox"
                    )
                controlled_ids = (locator.get_attribute("aria-controls") or "").split()
                if len(controlled_ids) != 1:
                    raise ValueError("Controlled option action requires one owned listbox")
                listbox = page.locator(f'[id={json.dumps(controlled_ids[0])}][role="listbox"]')
                if listbox.count() != 1:
                    raise ValueError("Controlled option action requires one owned listbox")
                if (listbox.get_attribute("aria-multiselectable") or "").casefold() == "true":
                    raise ValueError("Controlled option action cannot use a multi-select listbox")
                listbox.wait_for(state="visible", timeout=timeout)
                option = listbox.get_by_role("option", name=action.value, exact=True)
                if option.count() != 1 or not option.is_visible() or not option.is_enabled():
                    raise ValueError(
                        "Controlled option action requires one exact visible enabled option"
                    )
                option.click(timeout=timeout)
            elif action.kind is BrowserActionKind.CHECK:
                locator.check(timeout=timeout)
            elif action.kind is BrowserActionKind.UNCHECK:
                locator.uncheck(timeout=timeout)
            elif action.kind is BrowserActionKind.UPLOAD:
                if action.file_path is None:
                    raise ValueError("UPLOAD requires file_path")
                if action.verification.kind is VerificationKind.FILE_INPUT_SHA256:
                    proof = NativeUploadProof.model_validate_json(action.verification.value or "")
                    path = Path(action.file_path)
                    content = path.read_bytes()
                    if (
                        path.name != proof.name
                        or len(content) != proof.size
                        or hashlib.sha256(content).hexdigest() != proof.sha256
                    ):
                        raise ValueError("Immutable upload content changed")
                    # Send the verified bytes, never a second mutable path read.
                    locator.set_input_files(
                        {
                            "name": proof.name,
                            "mimeType": mimetypes.guess_type(proof.name)[0]
                            or "application/octet-stream",
                            "buffer": content,
                        },
                        timeout=timeout,
                    )
                else:
                    locator.set_input_files(action.file_path, timeout=timeout)
                session.uploads.append(Path(action.file_path).name)
            elif action.kind is BrowserActionKind.WAIT_FOR:
                locator.wait_for(state="visible", timeout=timeout)
            else:
                raise ValueError(f"Unsupported browser action {action.kind}")
        session.previous_action = action.kind.value
        session.current_url = page.url

    def _verify(self, session: WorkerSession, rule: BrowserVerification) -> bool:
        page = session.active_page
        if rule.kind is VerificationKind.FILE_INPUT_SHA256:
            if rule.locator is None or rule.value is None:
                return False
            proof = NativeUploadProof.model_validate_json(rule.value)
            locator = self._locator(page, rule.locator)
            if locator.count() != 1:
                return False
            actual = locator.evaluate("""async element => {
                if (element.tagName !== 'INPUT' || element.type !== 'file'
                        || element.files.length !== 1)
                    return null;
                const file = element.files[0];
                if (file.size > 25 * 1024 * 1024) return null;
                const hash = await crypto.subtle.digest('SHA-256', await file.arrayBuffer());
                return {name: file.name, size: file.size,
                    sha256: Array.from(new Uint8Array(hash))
                        .map(v => v.toString(16).padStart(2, '0')).join('')};
            }""")
            return isinstance(actual, dict) and bool(actual == proof.model_dump())
        if rule.kind is VerificationKind.APPLICATION_STAGE_ADVANCED:
            if rule.value is None:
                return False
            navigation = NativeNavigationProof.model_validate_json(rule.value)
            return verify_navigation(navigation, self._observe(session, publish_targets=False))
        if rule.kind is VerificationKind.NONE:
            return True
        if rule.kind is VerificationKind.URL_CONTAINS:
            return bool(rule.value and rule.value in page.url)
        if rule.kind is VerificationKind.URL_EQUALS:
            return rule.value is not None and page.url == rule.value
        if rule.kind is VerificationKind.TITLE_CONTAINS:
            return bool(rule.value and rule.value in page.title())
        if rule.kind is VerificationKind.TEXT_VISIBLE:
            return bool(rule.value and page.get_by_text(rule.value).first.is_visible())
        if rule.locator is None:
            return False
        locator = self._locator(page, rule.locator).first
        if rule.kind is VerificationKind.LOCATOR_VISIBLE:
            return locator.is_visible()
        if rule.kind is VerificationKind.VALUE_EQUALS:
            observed_value = locator.evaluate(
                """element => {
                  const tag = element.tagName.toLowerCase();
                  if (['input', 'textarea', 'select'].includes(tag)) {
                    return String(element.value);
                  }
                  if (['div', 'span'].includes(tag) && element.isContentEditable) {
                    return (element.textContent || '').trim().replace(/\\s+/g, ' ');
                  }
                  return null;
                }"""
            )
            return rule.value is not None and observed_value == rule.value
        if rule.kind is VerificationKind.SELECTED_LABEL_EQUALS:
            selected_label = locator.evaluate(
                "el => el.selectedOptions?.[0]?.textContent?.trim() || ''"
            )
            return rule.value is not None and selected_label == rule.value
        if rule.kind is VerificationKind.CHECKED_EQUALS:
            return locator.is_checked() is (rule.value != "false")
        return False

    def _observe(
        self, session: WorkerSession, *, publish_targets: bool = True
    ) -> BrowserObservation:
        if is_provider_setup(session.workflow_id):
            return self._provider_observation(session)
        page = session.active_page
        if page.is_closed():
            open_pages = [
                candidate for candidate in session.context.pages if not candidate.is_closed()
            ]
            if not open_pages:
                page = session.context.new_page()
                self._attach_page(session, page)
            else:
                page = open_pages[-1]
            session.active_page = page
        session.observation_sequence += 1
        pages = [candidate for candidate in session.context.pages if not candidate.is_closed()]
        tabs = [
            BrowserTab(
                index=index,
                url=candidate.url,
                title=candidate.title(),
                active=candidate is page,
            )
            for index, candidate in enumerate(pages)
        ]
        headings_raw: list[dict[str, object]] = page.locator("h1,h2,h3").evaluate_all(
            """els => els.filter(el => {
              const style = window.getComputedStyle(el);
              const rect = el.getBoundingClientRect();
              return style.visibility !== 'hidden' && style.display !== 'none' &&
                rect.width > 0 && rect.height > 0;
            }).slice(0, 50).map(el => ({
              level: Number(el.tagName.slice(1)),
              text: (el.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 300)
            })).filter(item => item.text)"""
        )
        headings = [BrowserHeading.model_validate(value) for value in headings_raw]
        structured_sources: dict[str, Any] = page.locator(
            'script[type="application/ld+json"]'
        ).evaluate_all(
            """els => {
              return {
                complete: els.length <= 20,
                scripts: els.slice(0, 20).map(el => {
                  const source = el.textContent || '';
                  return source.length <= 250000 ? source : null;
                })
              };
            }"""
        )
        structured_job_postings, structured_job_postings_complete = parse_structured_job_postings(
            structured_sources["scripts"],
            complete=structured_sources["complete"],
            max_records=100 if is_search_workflow(session.workflow_id) else 5,
        )
        controls_raw: list[dict[str, object]] = page.locator(
            "input:not([type='hidden']):not([type='password']),select,textarea,button,a,[role]"
        ).evaluate_all(
            """els => {
              const isVisible = el => {
                const style = window.getComputedStyle(el);
                const rect = el.getBoundingClientRect();
                return style.visibility !== 'hidden' && style.display !== 'none' &&
                  rect.width > 0 && rect.height > 0;
              };
              const ariaLabelledByText = el => (el.getAttribute('aria-labelledby') || '')
                .trim().split(/\\s+/).filter(Boolean)
                .map(id => document.getElementById(id)?.textContent || '')
                .join(' ').trim();
              const accessibleLabel = el => {
                const id = el.getAttribute('id') || '';
                const explicitLabel = id
                  ? document.querySelector(`label[for="${CSS.escape(id)}"]`)
                  : null;
                const wrappingLabel = el.closest('label');
                const labelledBy = ariaLabelledByText(el);
                const ariaLabel = el.getAttribute('aria-label') || '';
                const explicit = explicitLabel?.innerText || '';
                const wrapping = wrappingLabel?.innerText || '';
                const text = labelledBy || ariaLabel || explicit || wrapping || '';
                const source = labelledBy ? 'ARIA_LABELLEDBY' : ariaLabel ? 'ARIA_LABEL' :
                  explicit ? 'HTML_LABEL' : wrapping ? 'WRAPPING_LABEL' : 'NONE';
                return { text: text.trim().replace(/\\s+/g, ' ').slice(0, 300), source };
              };
              const semanticText = el => {
                if (!el) return '';
                const labelled = ariaLabelledByText(el);
                const aria = el.getAttribute('aria-label') || '';
                const legend = el.tagName?.toLowerCase() === 'fieldset'
                  ? el.querySelector(':scope > legend')?.textContent || '' : '';
                const heading = el.querySelector?.(
                  ':scope > h1,:scope > h2,:scope > h3,:scope > h4'
                )?.textContent || '';
                const controlText = el.matches?.('button,[role="button"]')
                  ? el.textContent || '' : '';
                return (labelled || aria || legend || heading || controlText || '')
                  .trim().replace(/\\s+/g, ' ').slice(0, 300);
              };
              const visibleEls = els.filter(isVisible).slice(0, 100);
              return visibleEls.map((el, index) => {
              const id = el.getAttribute('id') || '';
              const labelInfo = accessibleLabel(el);
              const label = labelInfo.text;
              const fieldset = el.closest('fieldset');
              const legend = fieldset?.querySelector(':scope > legend');
              const ancestors = [];
              for (
                let node = el.parentElement;
                node && ancestors.length < 10;
                node = node.parentElement
              ) {
                if (node.matches('fieldset,section,article,[role="group"],[data-form-section]')) {
                  const value = semanticText(node) || node.getAttribute('data-form-section') || '';
                  if (value) ancestors.unshift(value.slice(0, 300));
                }
              }
              const repeatContainer = el.closest('[data-repeat-group]');
              const declaredRepeatGroup = repeatContainer?.getAttribute('data-repeat-group') || '';
              const fieldIdentity = el.getAttribute('name') || '';
              const repeatPeers = fieldIdentity && !['radio', 'checkbox'].includes(
                (el.getAttribute('type') || '').toLowerCase()
              ) ? visibleEls.filter(candidate =>
                candidate.tagName === el.tagName &&
                (candidate.getAttribute('type') || '').toLowerCase() ===
                  (el.getAttribute('type') || '').toLowerCase() &&
                (candidate.getAttribute('name') || '') === fieldIdentity &&
                (!declaredRepeatGroup ||
                  candidate.closest('[data-repeat-group]')?.getAttribute('data-repeat-group') ===
                    declaredRepeatGroup)
              ) : [];
              const repeatGroup = declaredRepeatGroup ||
                (repeatPeers.length > 1 ? fieldIdentity : '');
              const conditionalContainer = el.closest('[data-conditional-region]');
              const conditionalRegion =
                conditionalContainer?.getAttribute('data-conditional-region') || '';
              const conditionalId = conditionalContainer?.getAttribute('id') || '';
              const conditionalController = conditionalId
                ? document.querySelector(`[aria-controls~="${CSS.escape(conditionalId)}"]`) : null;
              const widgetPopup = (el.getAttribute('aria-haspopup') || '').toLowerCase();
              const controlledIds = (el.getAttribute('aria-controls') || '')
                .trim().split(/\\s+/).filter(Boolean);
              const controlledListbox = controlledIds
                .map(value => document.getElementById(value))
                .find(candidate => candidate?.getAttribute('role') === 'listbox');
              const widgetOptions = controlledListbox
                ? Array.from(controlledListbox.querySelectorAll('[role="option"]'))
                    .filter(option => isVisible(option) &&
                      !option.hasAttribute('disabled') &&
                      (option.getAttribute('aria-disabled') || '').toLowerCase() !== 'true')
                    .slice(0, 100).map(option => ({
                      value: (option.getAttribute('data-value') || option.textContent || '')
                        .trim().slice(0, 500),
                      label: (option.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 300)
                    })) : [];
              const resolvedHref = 'href' in el ? String(el.href || '') : '';
              let hrefHasCredentials = false;
              try {
                const parsedHref = new URL(resolvedHref);
                hrefHasCredentials = Boolean(parsedHref.username || parsedHref.password);
              } catch (_error) {
                hrefHasCredentials = false;
              }
              return {
                index,
                id,
                tag: el.tagName.toLowerCase(),
                type: el.getAttribute('type') || '',
                role: el.getAttribute('role') || '',
                name: label || el.getAttribute('name') || '',
                fieldName: el.getAttribute('name') || '',
                groupLabel: (legend?.textContent || '').trim().slice(0, 300),
                label,
                labelSource: labelInfo.source,
                text: (el.innerText || '').trim().slice(0, 200),
                href: el.getAttribute('href') || '',
                resolvedHref,
                hrefHasQuery: resolvedHref.includes('?'),
                hrefHasFragment: resolvedHref.includes('#'),
                hrefHasCredentials,
                hrefDownload: el.hasAttribute('download'),
                canonicalField: el.getAttribute('data-canonical-field') || '',
                sectionPath: ancestors,
                repeatGroup: repeatGroup.slice(0, 200),
                repeatIndex: repeatPeers.length ? repeatPeers.indexOf(el) : null,
                repeatCount: Math.max(1, repeatPeers.length),
                conditionalRegion: conditionalRegion.slice(0, 200),
                conditionalTrigger: semanticText(conditionalController),
                widgetPopup: widgetPopup.slice(0, 40),
                widgetExpanded: el.hasAttribute('aria-expanded')
                  ? (el.getAttribute('aria-expanded') || '').toLowerCase() === 'true' : null,
                widgetMultiselectable:
                  (controlledListbox?.getAttribute('aria-multiselectable') || '')
                    .toLowerCase() === 'true',
                widgetSearchable: el.getAttribute('role') === 'combobox' &&
                  (el.tagName.toLowerCase() === 'input' || Boolean(el.isContentEditable)),
                widgetContenteditable: Boolean(el.isContentEditable),
                widgetControlsOneVisibleListbox: controlledIds.length === 1 &&
                  Boolean(controlledListbox && isVisible(controlledListbox)),
                accept: el.getAttribute('accept') || '',
                checked: 'checked' in el ? Boolean(el.checked) : false,
                maxLength: 'maxLength' in el && el.maxLength > 0 ? el.maxLength : null,
                min: el.getAttribute('min') || null,
                max: el.getAttribute('max') || null,
                minDate: el.getAttribute('type') === 'date' ? el.getAttribute('min') : null,
                maxDate: el.getAttribute('type') === 'date' ? el.getAttribute('max') : null,
                options: widgetOptions.length
                  ? widgetOptions : el.tagName.toLowerCase() === 'select'
                  ? Array.from(el.options).slice(0, 100).map(option => ({
                      value: option.value,
                      label: option.textContent?.trim().slice(0, 300) || option.value
                    }))
                  : el.getAttribute('type') === 'radio' && el.getAttribute('name')
                  ? visibleEls.filter(candidate =>
                      candidate.getAttribute('type') === 'radio' &&
                      candidate.getAttribute('name') === el.getAttribute('name')
                    ).slice(0, 100).map(candidate => {
                      const candidateLabel = accessibleLabel(candidate);
                      return {
                        value: 'value' in candidate ? String(candidate.value).slice(0, 500) : '',
                        label: candidateLabel.text,
                        locator: candidateLabel.text
                          ? {
                              strategy: candidateLabel.source === 'ARIA_LABELLEDBY'
                                ? 'ROLE' : 'LABEL',
                              value: candidateLabel.source === 'ARIA_LABELLEDBY'
                                ? 'radio' : candidateLabel.text,
                              name: candidateLabel.source === 'ARIA_LABELLEDBY'
                                ? candidateLabel.text : null,
                              exact: true
                            }
                          : null
                      };
                    })
                  : [],
                required: el.hasAttribute('required') ||
                  (el.getAttribute('aria-required') || '').toLowerCase() === 'true',
                nativeRequired: el.hasAttribute('required'),
                accessibleRequired:
                  (el.getAttribute('aria-required') || '').toLowerCase() === 'true',
                disabled: el.matches(':disabled') ||
                  (el.getAttribute('aria-disabled') || '').toLowerCase() === 'true',
                nativeDisabled: el.matches(':disabled'),
                inheritedDisabled: !el.hasAttribute('disabled') && el.matches(':disabled'),
                accessibleDisabled:
                  (el.getAttribute('aria-disabled') || '').toLowerCase() === 'true',
                readOnly: el.hasAttribute('readonly') ||
                  (el.getAttribute('aria-readonly') || '').toLowerCase() === 'true',
                nativeReadOnly: el.hasAttribute('readonly'),
                accessibleReadOnly:
                  (el.getAttribute('aria-readonly') || '').toLowerCase() === 'true',
                busy: (el.getAttribute('aria-busy') || '').toLowerCase() === 'true' ||
                  (el.closest('form')?.getAttribute('aria-busy') || '').toLowerCase() === 'true',
                controlBusy:
                  (el.getAttribute('aria-busy') || '').toLowerCase() === 'true',
                formBusy:
                  (el.closest('form')?.getAttribute('aria-busy') || '').toLowerCase() === 'true',
                inert: Boolean(el.closest('[inert]')),
                directInert: el.hasAttribute('inert'),
                inheritedInert: !el.hasAttribute('inert') && Boolean(el.closest('[inert]')),
                accessibilityHidden: Boolean(el.closest('[aria-hidden="true" i]')),
                directAccessibilityHidden:
                  (el.getAttribute('aria-hidden') || '').toLowerCase() === 'true',
                inheritedAccessibilityHidden:
                  (el.getAttribute('aria-hidden') || '').toLowerCase() !== 'true' &&
                  Boolean(el.closest('[aria-hidden="true" i]')),
                visible: true,
                willValidate: 'willValidate' in el ? Boolean(el.willValidate) : false,
                constraintSatisfied: 'willValidate' in el && el.willValidate && el.validity
                  ? Boolean(el.validity.valid) : false,
                accessibleInvalid:
                  (el.getAttribute('aria-invalid') || '').toLowerCase() !== '' &&
                  (el.getAttribute('aria-invalid') || '').toLowerCase() !== 'false'
              };
            }).filter((item, index, items) =>
              item.type !== 'radio' ||
              items.findIndex(candidate =>
                candidate.type === 'radio' &&
                candidate.fieldName === item.fieldName
              ) === index
            );
            }"""
        )
        form_signatures = page.locator("form").evaluate_all(
            """els => els.map(el => Array.from(el.elements)
              .filter(control => {
                const type = control.getAttribute('type') || '';
                const style = window.getComputedStyle(control);
                const rect = control.getBoundingClientRect();
                return type !== 'hidden' && type !== 'password' &&
                  style.visibility !== 'hidden' && style.display !== 'none' &&
                  rect.width > 0 && rect.height > 0;
              })
              .map(control => control.name || control.id || control.type))"""
        )
        fingerprint_source = json.dumps(
            {
                "origin": _origin(page.url),
                "path": urlsplit(page.url).path,
                "title": page.title(),
                "headings": [value.model_dump(mode="json") for value in headings],
                "structured_job_postings": [
                    value.model_dump(mode="json") for value in structured_job_postings
                ],
                "structured_job_postings_complete": structured_job_postings_complete,
                "forms": form_signatures,
                "controls": [
                    [
                        item.get("tag"),
                        item.get("type"),
                        item.get("role"),
                        item.get("name"),
                    ]
                    for item in controls_raw
                ],
            },
            sort_keys=True,
        )
        fingerprint = hashlib.sha256(fingerprint_source.encode()).hexdigest()[:32]
        screenshot_path = (
            session.artifact_dir / f"observation-{session.observation_sequence:04d}.png"
        )
        page.screenshot(path=str(screenshot_path), full_page=True)
        try:
            accessibility = page.locator("body").aria_snapshot(timeout=5_000)
        except Exception:
            accessibility = ""
        try:
            visible_text = page.locator("body").inner_text(timeout=5_000)
        except Exception:
            visible_text = ""
        try:
            validation_errors = page.locator(
                "[aria-invalid='true'],[role='alert'],.error,.validation-error"
            ).all_inner_texts()
        except Exception:
            validation_errors = []
        page_type = page.locator("body").get_attribute("data-page-type") or "UNKNOWN"
        session.current_url = page.url
        observation = BrowserObservation(
            sequence=session.observation_sequence,
            url=page.url,
            title=page.title(),
            origin=_origin(page.url),
            page_type=page_type[:100],
            page_fingerprint=fingerprint,
            headings=headings,
            structured_job_postings=structured_job_postings,
            structured_job_postings_complete=structured_job_postings_complete,
            tabs=tabs,
            accessibility_snapshot=accessibility[:20_000],
            visible_text=visible_text[:12_000],
            controls=[BrowserObservedControl.model_validate(value) for value in controls_raw],
            validation_errors=_bounded(validation_errors),
            modals=_bounded(session.modals),
            console_errors=_bounded(session.console_errors),
            network_failures=_bounded(session.network_failures),
            upload_status=_bounded(session.uploads),
            download_status=_bounded(session.downloads),
            screenshot_path=str(screenshot_path),
            trace_path=session.trace_path,
            previous_action=session.previous_action,
            observed_at=datetime.now(UTC),
        )
        account_material = {
            "cookies": sorted(
                [
                    {key: cookie.get(key) for key in ("name", "domain", "path", "value")}
                    for cookie in session.context.cookies()
                ],
                key=lambda item: (str(item["domain"]), str(item["path"]), str(item["name"])),
            ),
            "storage": page.evaluate(
                "() => ({local: {...localStorage}, session: {...sessionStorage}})"
            ),
        }
        account_fingerprint = hmac.new(
            self._context_key,
            json.dumps(account_material, sort_keys=True, separators=(",", ":")).encode(),
            hashlib.sha256,
        ).hexdigest()
        observation = observation.model_copy(
            update={
                "authority_context": BrowserAuthorityContext(
                    browser_context_id=session.browser_context_id,
                    account_context_fingerprint=account_fingerprint,
                    current_url_fingerprint=hmac.new(
                        self._context_key, page.url.encode(), hashlib.sha256
                    ).hexdigest(),
                ),
            }
        )
        if session.private_navigation:

            def sanitized(url: str) -> str:
                parsed = urlsplit(url)
                return urlunsplit(
                    (parsed.scheme, parsed.netloc.rsplit("@", 1)[-1], parsed.path, "", "")
                )

            observation = observation.model_copy(
                update={
                    "private_context": BrowserPrivateContext(
                        browser_context_id=session.browser_context_id,
                        target_fingerprint=session.target_fingerprint,
                        current_url_fingerprint=hmac.new(
                            self._context_key, page.url.encode(), hashlib.sha256
                        ).hexdigest(),
                        account_context_fingerprint=account_fingerprint,
                    ),
                    "url": sanitized(observation.url),
                    "tabs": [
                        tab.model_copy(update={"url": sanitized(tab.url)})
                        for tab in observation.tabs
                    ],
                    "structured_job_postings": [
                        posting.model_copy(
                            update={
                                "source_url": sanitized(posting.source_url)
                                if posting.source_url
                                else None
                            }
                        )
                        for posting in observation.structured_job_postings
                    ],
                }
            )
        elif publish_targets and not is_search_workflow(session.workflow_id):
            observation = self._targets.capture(session.session_id, observation, controls_raw)
        session.latest_observation = observation
        return observation


def _response(request_id: object, *, result: object = None, error: Exception | None = None) -> str:
    payload: dict[str, object] = {"id": request_id}
    if error is None:
        payload["result"] = result
    else:
        # Exceptions may embed raw destination queries, account values, page text,
        # or credentials. This boundary covers every method, including failures
        # before private-session registration and later observe/verify/stop calls.
        static_codes = {
            "BROWSER_STARTUP_TIMEOUT",
            "BROWSER_STARTUP_OS_ERROR",
            "BROWSER_STARTUP_ERROR",
            "TARGET_URL_NOT_ADMISSIBLE",
            "TARGET_REFERENCE_EXPIRED_OR_CONSUMED",
            "TARGET_REFERENCE_NO_LONGER_MATCHES",
            "SOURCE_OBSERVATION_STALE",
            "TARGET_REFERENCE_UNAVAILABLE",
            "TARGET_CONTROL_NO_LONGER_UNIQUE",
            "TARGET_REQUIRES_NEW_ISOLATED_PROFILE",
            "TARGET_PROFILE_MUST_BE_UNUSED",
            "DESTINATION_BINDING_REQUIRED",
            "PRIVATE_TARGET_REQUIRES_FRESH_ADMISSION",
            "SEARCH_ADMISSION_REQUIRED",
            "SEARCH_CAPTURE_ONLY",
            "SEARCH_REQUIRES_FRESH_REVIEW",
        }
        message = str(error)
        code = message if message in static_codes else "BROWSER_WORKER_OPERATION_FAILED"
        payload["error"] = {"type": type(error).__name__, "message": code}
    return json.dumps(payload, separators=(",", ":"), default=str)


def main() -> None:
    worker = BrowserWorker()
    try:
        for line in sys.stdin:
            if not line.strip():
                continue
            request: dict[str, Any] = json.loads(line)
            request_id = request.get("id")
            method = request.get("method")
            params = request.get("params", {})
            try:
                if method == "start_session":
                    result = worker.start_session(params)
                elif method == "stop_provider_setup":
                    result = worker.stop_provider_setup(params)
                elif method == "start_provider_setup":
                    result = worker.start_provider_setup(params)
                elif method == "start_search_session":
                    result = worker.start_search_session(params)
                elif method == "start_target_session":
                    result = worker.start_target_session(params)
                elif method == "observe":
                    result = worker.observe(str(params["session_id"]))
                elif method == "execute":
                    result = worker.execute(str(params["session_id"]), params["action"])
                elif method == "execute_permitted":
                    result = worker.execute_permitted(
                        str(params["session_id"]), params["action"], params["operation_scope"]
                    )
                elif method == "verify_postcondition":
                    result = worker.verify_postcondition(
                        str(params["session_id"]), params["verification"]
                    )
                elif method == "restart_session":
                    result = worker.restart_session(str(params["session_id"]))
                elif method == "stop_session":
                    result = worker.stop_session(str(params["session_id"]))
                elif method == "shutdown":
                    print(_response(request_id, result={"stopped": True}), flush=True)
                    return
                else:
                    raise ValueError(f"Unknown worker method {method}")
                print(_response(request_id, result=result), flush=True)
            except Exception as error:
                print(_response(request_id, error=error), flush=True)
    finally:
        worker.close()


if __name__ == "__main__":
    main()
