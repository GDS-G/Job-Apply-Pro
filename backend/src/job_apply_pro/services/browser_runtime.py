from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from collections.abc import Callable
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from shutil import rmtree
from threading import RLock
from typing import Never, Protocol
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from job_apply_pro.browser.operation_permits import (
    OperationPermitError,
    RuntimeOperationAuthority,
    RuntimeOperationPermit,
    RuntimeOperationPermits,
    WorkerOperationScope,
)
from job_apply_pro.domain.browser import (
    BrowserAction,
    BrowserActionDisposition,
    BrowserActionKind,
    BrowserActionResult,
    BrowserControlKind,
    BrowserEngine,
    BrowserFieldReconciliationApproval,
    BrowserFieldReconciliationPreview,
    BrowserFieldReconciliationResult,
    BrowserNavigationReconciliationApproval,
    BrowserNavigationReconciliationPreview,
    BrowserNavigationReconciliationResult,
    BrowserObservation,
    BrowserPermission,
    BrowserProfileCleanupApproval,
    BrowserProfileCleanupPreview,
    BrowserProfileCleanupResult,
    BrowserProfileRetirementApproval,
    BrowserProfileRetirementPreview,
    BrowserProfileRetirementResult,
    BrowserProfileSnapshot,
    BrowserProfileState,
    BrowserSessionCreate,
    BrowserSessionRecord,
    BrowserSessionSnapshot,
    BrowserSessionState,
    BrowserSubmissionReconciliationApproval,
    BrowserSubmissionReconciliationPreview,
    BrowserSubmissionReconciliationResult,
    BrowserUploadReconciliationApproval,
    BrowserUploadReconciliationPreview,
    BrowserUploadReconciliationResult,
    BrowserVerification,
    ConfirmationState,
    SemanticLocator,
    VerificationKind,
)
from job_apply_pro.domain.checkpoints import EncryptedCheckpointRecord
from job_apply_pro.domain.employer_handoff import EmployerHandoffAdmission, EmployerHandoffApproval
from job_apply_pro.domain.external_effects import (
    ExternalEffectKind,
    ExternalEffectReconciliationKind,
    ExternalEffectReconciliationStatus,
    ExternalEffectStatus,
)
from job_apply_pro.domain.greenhouse_form import GreenhouseFormAction, GreenhouseFormStage
from job_apply_pro.domain.portals import PortalCapability, PortalKind
from job_apply_pro.domain.provider_setup import (
    ProviderSetupAuthority,
    ProviderSetupScope,
    is_provider_setup,
    validate_provider_profile,
)
from job_apply_pro.domain.search_execution import (
    SearchSessionAuthority,
    SearchSessionScope,
    is_search_workflow,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.portals.catalog import (
    PortalCatalog,
    PortalCatalogError,
    confirmation_identifier,
)
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.services.external_effects import (
    ExternalEffectConsumedError,
    ExternalEffectService,
)
from job_apply_pro.services.greenhouse_form import (
    GreenhouseFormContractError,
    GreenhouseFormContractService,
)
from job_apply_pro.storage.employer_handoff_repository import (
    EmployerHandoffConflictError,
    EmployerHandoffRepository,
)
from job_apply_pro.storage.external_effect_repository import ExternalEffectConflictError
from job_apply_pro.storage.repository_contracts import (
    BrowserRuntimeRepositoryProtocol,
    CheckpointRepositoryProtocol,
    WorkbenchRepositoryProtocol,
)


class BrowserRuntimeError(RuntimeError):
    pass


class BrowserPolicyError(BrowserRuntimeError):
    pass


class BrowserSessionStateError(BrowserRuntimeError):
    pass


class BrowserActionUncertainError(BrowserSessionStateError):
    pass


class BrowserReconciliationUnprovenError(BrowserSessionStateError):
    pass


_RECONCILABLE_FIELD_ACTIONS = {
    BrowserActionKind.FILL,
    BrowserActionKind.SELECT_LABEL,
    BrowserActionKind.CHOOSE_CONTROLLED_OPTION,
    BrowserActionKind.CHECK,
    BrowserActionKind.UNCHECK,
}
_RECONCILABLE_FIELD_VERIFICATIONS = {
    VerificationKind.VALUE_EQUALS,
    VerificationKind.SELECTED_LABEL_EQUALS,
    VerificationKind.CHECKED_EQUALS,
}
_FIELD_ACTION_INTENT = "Populate one explicitly approved application field"
_GREENHOUSE_NAVIGATION_INTENT = "Advance the exact reviewed Greenhouse form by one control"
_GREENHOUSE_UPLOAD_INTENT = "Upload the exact reviewed immutable application document"
_GREENHOUSE_SUBMISSION_INTENT = "Submit the exact reviewed application"
_GREENHOUSE_DOCUMENT_SUFFIXES = {".doc", ".docx", ".pdf"}
_GREENHOUSE_STAGE_ORDER = {
    GreenhouseFormStage.APPLICATION: 1,
    GreenhouseFormStage.DOCUMENTS: 2,
    GreenhouseFormStage.QUESTIONNAIRE: 3,
    GreenhouseFormStage.REVIEW: 4,
    GreenhouseFormStage.CONFIRMATION: 5,
}
_GREENHOUSE_PAGE_STAGES = {
    "APPLICATION_FORM": GreenhouseFormStage.APPLICATION,
    "DOCUMENT_UPLOAD": GreenhouseFormStage.DOCUMENTS,
    "QUESTIONNAIRE": GreenhouseFormStage.QUESTIONNAIRE,
    "SUBMISSION_REVIEW": GreenhouseFormStage.REVIEW,
    "CONFIRMATION": GreenhouseFormStage.CONFIRMATION,
}
_ACTIVE_PROFILE_STATES = {
    BrowserSessionState.STARTING,
    BrowserSessionState.ACTIVE,
    BrowserSessionState.USER_TAKEOVER,
}
_PROFILE_INVENTORY_LIMIT = 200_000
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_PROFILE_LIFECYCLE_LOCK = RLock()
_CLEANUP_ID_PATTERN = r"[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"
_PROFILE_QUARANTINE_PATTERN = re.compile(
    rf"^\.retiring-(?P<profile>[A-Za-z0-9_-]{{1,80}})-(?P<cleanup>{_CLEANUP_ID_PATTERN})$"
)


def _serialize_profile_lifecycle[**P, R](
    function: Callable[P, R],
) -> Callable[P, R]:
    @wraps(function)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
        with _PROFILE_LIFECYCLE_LOCK:
            return function(*args, **kwargs)

    return wrapped


class BrowserWorkerProtocol(Protocol):
    @property
    def running(self) -> bool: ...

    def call(
        self,
        method: str,
        params: dict[str, object],
        *,
        timeout_seconds: float | None = None,
    ) -> dict[str, object]: ...


def _origin(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise BrowserPolicyError("Browser navigation requires an HTTP or HTTPS origin")
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{parsed.hostname.lower()}{port}"


def _is_loopback(origin: str) -> bool:
    hostname = urlsplit(origin).hostname
    return hostname in {"localhost", "127.0.0.1", "::1"}


def _public_snapshot(record: BrowserSessionRecord) -> BrowserSessionSnapshot:
    return BrowserSessionSnapshot.model_validate(record.model_dump())


def _is_reparse_point(path: Path) -> bool:
    details = path.lstat()
    return path.is_symlink() or bool(getattr(details, "st_file_attributes", 0) & _REPARSE_POINT)


def _profile_inventory(profile_dir: Path) -> tuple[list[tuple[str, str, int, int]], int]:
    if not profile_dir.is_dir() or _is_reparse_point(profile_dir):
        raise BrowserPolicyError(
            "Browser profile storage is missing or unsafe; use a new profile name"
        )
    entries: list[tuple[str, str, int, int]] = []
    total_bytes = 0

    def walk(directory: Path, relative: Path) -> None:
        nonlocal total_bytes
        for entry in sorted(os.scandir(directory), key=lambda value: value.name.casefold()):
            path = Path(entry.path)
            details = entry.stat(follow_symlinks=False)
            child_relative = relative / entry.name
            if entry.is_symlink() or bool(
                getattr(details, "st_file_attributes", 0) & _REPARSE_POINT
            ):
                raise BrowserPolicyError(
                    "Browser profile storage contains a reparse point; manual review is required"
                )
            if stat.S_ISDIR(details.st_mode):
                kind = "directory"
                size = 0
                modified_ns = 0
            elif stat.S_ISREG(details.st_mode):
                kind = "file"
                size = details.st_size
                modified_ns = details.st_mtime_ns
                total_bytes += size
            else:
                raise BrowserPolicyError(
                    "Browser profile storage contains an unsupported filesystem entry"
                )
            entries.append((child_relative.as_posix(), kind, size, modified_ns))
            if len(entries) > _PROFILE_INVENTORY_LIMIT:
                raise BrowserPolicyError(
                    "Browser profile inventory is too large for reviewed retirement"
                )
            if kind == "directory":
                walk(path, child_relative)

    entries.append((".", "directory", 0, 0))
    walk(profile_dir, Path())
    return entries, total_bytes


def _inventory_fingerprint(entries: list[tuple[str, str, int, int]]) -> str:
    payload = json.dumps(entries, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _profile_quarantine_path(engine_root: Path, profile_name: str, cleanup_id: str) -> Path:
    return engine_root / f".retiring-{profile_name}-{cleanup_id}"


def _profile_quarantines(
    engine_root: Path, profile_name: str
) -> tuple[list[tuple[str, Path]], bool]:
    if not os.path.lexists(engine_root):
        return [], False
    if not engine_root.is_dir() or _is_reparse_point(engine_root):
        return [], True
    discovered: list[tuple[str, Path]] = []
    unsafe = False
    scanned = 0
    expected_prefix = f".retiring-{profile_name}-".casefold()
    for entry in os.scandir(engine_root):
        scanned += 1
        if scanned > _PROFILE_INVENTORY_LIMIT:
            return discovered, True
        match = _PROFILE_QUARANTINE_PATTERN.fullmatch(entry.name)
        if match is None:
            if entry.name.casefold().startswith(expected_prefix):
                unsafe = True
            continue
        if match.group("profile").casefold() != profile_name.casefold():
            continue
        path = Path(entry.path)
        details = entry.stat(follow_symlinks=False)
        if (
            match.group("profile") != profile_name
            or entry.is_symlink()
            or bool(getattr(details, "st_file_attributes", 0) & _REPARSE_POINT)
            or not stat.S_ISDIR(details.st_mode)
        ):
            unsafe = True
            continue
        discovered.append((match.group("cleanup"), path))
    return sorted(discovered), unsafe


class BrowserRuntimeService:
    def __init__(
        self,
        repository: BrowserRuntimeRepositoryProtocol,
        workbench: WorkbenchRepositoryProtocol,
        checkpoints: CheckpointRepositoryProtocol,
        cipher: SensitiveDataCipher,
        worker: BrowserWorkerProtocol,
        external_effects: ExternalEffectService,
        *,
        browser_data_dir: Path,
        browser_artifact_dir: Path,
        default_headless: bool,
        automation_enabled: bool,
        employer_handoffs: EmployerHandoffRepository | None = None,
    ) -> None:
        self._repository = repository
        self._workbench = workbench
        self._checkpoints = checkpoints
        self._cipher = cipher
        self._worker = worker
        self._external_effects = external_effects
        self._browser_data_dir = browser_data_dir.resolve()
        self._browser_artifact_dir = browser_artifact_dir.resolve()
        self._default_headless = default_headless
        self._automation_enabled = automation_enabled
        if automation_enabled and employer_handoffs is None:
            raise BrowserPolicyError("External browser runtime requires employer admission storage")
        self._employer_handoffs = employer_handoffs
        self._operation_permits = RuntimeOperationPermits()
        self._confirmed_operations: dict[
            str, tuple[BrowserActionResult, WorkerOperationScope, str]
        ] = {}

    @_serialize_profile_lifecycle
    def create_session(self, command: BrowserSessionCreate) -> BrowserSessionSnapshot:
        if is_search_workflow(command.workflow_id) or is_provider_setup(command.workflow_id):
            raise BrowserPolicyError("Saved search sessions require dedicated native admission")
        return self._create_session(command)

    @_serialize_profile_lifecycle
    def create_provider_setup(
        self, scope: ProviderSetupScope, authority: ProviderSetupAuthority
    ) -> BrowserSessionSnapshot:
        authority.validate_provider_setup(scope)
        for prior in self._repository.list_snapshots():
            if prior.profile_name == scope.profile_name and prior.state in {
                BrowserSessionState.FAILED,
                BrowserSessionState.STARTING,
            }:
                raise BrowserPolicyError("Prior provider launch outcome requires explicit close")
        command = BrowserSessionCreate.model_validate(
            {
                "workflow_id": scope.workflow_id,
                "start_url": scope.start_url,
                "profile_name": scope.profile_name,
                "headless": False,
                "allowed_origins": scope.allowed_origins,
            }
        )
        return self._create_session(command, provider_scope=scope, provider_authority=authority)

    @_serialize_profile_lifecycle
    def close_provider_setup(self, session_id: str) -> BrowserSessionSnapshot:
        record = self._record(session_id)
        if not is_provider_setup(record.workflow_id):
            raise BrowserPolicyError("Dedicated provider session required")
        if record.state == BrowserSessionState.STOPPED:
            return _public_snapshot(record)
        _, candidate, provider = record.workflow_id.split(":")
        scope = ProviderSetupScope.model_validate(
            {"profile_id": candidate, "provider": provider, "browser_session_id": session_id}
        )
        if record.profile_name != scope.profile_name or set(record.allowed_origins) != set(
            scope.allowed_origins
        ):
            raise BrowserPolicyError("Provider close scope changed")
        self._worker.call("stop_provider_setup", {"provider_scope": scope.model_dump(mode="json")})
        return _public_snapshot(self._repository.set_state(session_id, BrowserSessionState.STOPPED))

    @_serialize_profile_lifecycle
    def create_search_session(
        self, scope: SearchSessionScope, authority: SearchSessionAuthority
    ) -> BrowserSessionSnapshot:
        """Internal startup only. No application record or browser-action permit is created."""
        authority.validate_search_session(scope)
        binding = scope.account.binding
        command = BrowserSessionCreate.model_validate(
            {
                "workflow_id": scope.workflow_id,
                "start_url": scope.policy.policy.saved_search_url,
                "engine": binding.browser_engine,
                "profile_name": binding.browser_profile_name,
                "headless": False,
                "allowed_origins": list(binding.allowed_origins),
            }
        )
        if str(command.start_url) != scope.policy.policy.saved_search_url:
            raise BrowserPolicyError("Saved search URL would be normalized; review the exact URL")
        return self._create_session(command, search_scope=scope, search_authority=authority)

    @_serialize_profile_lifecycle
    def create_employer_target(
        self, admission_id: str, approval: EmployerHandoffApproval
    ) -> BrowserSessionSnapshot:
        repository = self._employer_handoffs
        if repository is None:
            raise BrowserPolicyError("Employer admission storage is unavailable")
        admission = repository.admission(admission_id)
        if (
            admission.review_fingerprint != approval.expected_review_fingerprint
            or admission.target.origin != approval.approved_target_origin
            or admission.state != "PREPARED"
            or admission.expires_at <= utc_now()
        ):
            raise BrowserPolicyError("Employer admission is stale or mismatched")
        source = self._active_record(admission.context.source_session_id, allow_takeover=True)
        observed = source.observation
        if (
            source.workflow_id != admission.context.source_workflow_id
            or observed is None
            or observed.page_fingerprint != admission.source_page_fingerprint
            or observed.sequence != admission.target.source_sequence
            or not any(
                c.control_key == admission.control_key and c.observed_target == admission.target
                for c in observed.controls
            )
        ):
            raise BrowserPolicyError("Employer source observation changed after review")
        self._ensure_no_unresolved_effect(source.id)
        command = BrowserSessionCreate.model_validate(
            {
                "workflow_id": admission.context.workflow_id,
                "start_url": admission.target.display_url,
                "engine": source.engine,
                "profile_name": admission.target_profile_name,
                "headless": source.headless,
                "allowed_origins": [admission.target.origin],
            }
        )
        return self._create_session(command, target_admission=admission)

    def _create_session(
        self,
        command: BrowserSessionCreate,
        *,
        target_admission: EmployerHandoffAdmission | None = None,
        provider_scope: ProviderSetupScope | None = None,
        provider_authority: ProviderSetupAuthority | None = None,
        search_scope: SearchSessionScope | None = None,
        search_authority: SearchSessionAuthority | None = None,
    ) -> BrowserSessionSnapshot:
        if provider_scope is not None:
            if (
                provider_authority is None
                or search_scope is not None
                or target_admission is not None
                or command.workflow_id != provider_scope.workflow_id
            ):
                raise BrowserPolicyError("Exact provider setup scope required")
            provider_authority.validate_provider_setup(provider_scope)
        elif is_provider_setup(command.workflow_id):
            raise BrowserPolicyError("Dedicated provider setup admission required")
        if search_scope is not None:
            if (
                target_admission is not None
                or search_authority is None
                or command.workflow_id != search_scope.workflow_id
            ):
                raise BrowserPolicyError("Search scope is not a target or application workflow")
            search_authority.validate_search_session(search_scope)
        elif is_search_workflow(command.workflow_id):
            raise BrowserPolicyError("Saved search admission is required")
        if (
            provider_scope is None
            and search_scope is None
            and self._workbench.get_snapshot(command.workflow_id) is None
        ):
            raise LookupError(f"Workflow {command.workflow_id} was not found")
        start_url = str(command.start_url)
        start_origin = _origin(start_url)
        allowed_origins = {start_origin}
        allowed_origins.update(_origin(value) for value in command.allowed_origins)
        normalized_origins = sorted(allowed_origins)
        if (
            provider_scope is None
            and search_scope is None
            and target_admission is None
            and self._employer_handoffs is not None
        ):
            try:
                self._employer_handoffs.require_direct_scope(
                    command.workflow_id, normalized_origins, allow_source_less_read=True
                )
            except EmployerHandoffConflictError as error:
                raise BrowserPolicyError(str(error)) from None
        if not self._automation_enabled and not all(
            _is_loopback(origin) for origin in allowed_origins
        ):
            raise BrowserPolicyError(
                "External browser origins remain disabled; use a loopback fixture URL"
            )
        if command.profile_name.casefold().startswith("provider-"):
            owner: UUID | str
            provider: str
            if command.engine != BrowserEngine.CHROMIUM:
                raise BrowserPolicyError("Managed provider profiles require their original engine")
            if provider_scope is not None:
                owner, provider = provider_scope.profile_id, provider_scope.provider
            elif search_scope is not None:
                owner, provider = (
                    search_scope.profile_id,
                    search_scope.policy.policy.portal.value.lower(),
                )
            else:
                workflow = self._workbench.get_snapshot(command.workflow_id)
                if workflow is None:
                    raise BrowserPolicyError(
                        "Managed provider profile requires a candidate workflow"
                    )
                owner = workflow.profile_id
                provider = command.profile_name.split("-")[1]
            try:
                validate_provider_profile(command.profile_name, owner, provider, normalized_origins)
            except ValueError as error:
                raise BrowserPolicyError(str(error)) from None
        engine_root = self._browser_data_dir / command.engine.value
        profile_dir = engine_root / command.profile_name
        if os.path.lexists(engine_root) and _is_reparse_point(engine_root):
            raise BrowserPolicyError("Browser engine storage is a reparse point")
        profile_history = [
            existing
            for existing in self._repository.list_snapshots()
            if existing.profile_name.casefold() == command.profile_name.casefold()
            and existing.engine is command.engine
        ]
        if self._employer_handoffs is not None and any(
            self._employer_handoffs.is_private_session(existing.id) for existing in profile_history
        ):
            raise BrowserPolicyError("Private target profiles require a fresh isolated admission")
        if target_admission is not None and profile_history:
            raise BrowserPolicyError("Employer target requires a new unused profile")
        for existing in profile_history:
            if existing.state in _ACTIVE_PROFILE_STATES:
                raise BrowserSessionStateError(
                    f"Browser profile {command.profile_name} is already in use"
                )
        if any(existing.profile_name != command.profile_name for existing in profile_history):
            raise BrowserPolicyError(
                "Browser profile names are case-insensitive; reuse the exact saved spelling"
            )
        historical_origin_sets = {
            tuple(sorted(existing.allowed_origins)) for existing in profile_history
        }
        if len(historical_origin_sets) > 1:
            raise BrowserPolicyError(
                "Browser profile has conflicting historical origin bindings; use a new profile name"
            )
        if historical_origin_sets and tuple(normalized_origins) not in historical_origin_sets:
            raise BrowserPolicyError(
                "Browser profile is already bound to another exact origin set; "
                "use a new profile name"
            )
        if profile_history and (not profile_dir.is_dir() or _is_reparse_point(profile_dir)):
            raise BrowserPolicyError(
                "Browser profile storage was retired, removed, or made unsafe; "
                "use a new profile name"
            )
        if not profile_history and os.path.lexists(profile_dir):
            raise BrowserPolicyError(
                "Untracked browser profile storage already exists; use a new profile name"
            )
        session_id = (
            str(search_scope.browser_session_id) if search_scope is not None else str(uuid4())
        )
        if provider_scope is not None:
            session_id = str(provider_scope.browser_session_id)
        now = utc_now()
        profile_dir = profile_dir.resolve()
        artifact_dir = (self._browser_artifact_dir / session_id).resolve()
        profile_dir.mkdir(parents=True, exist_ok=True)
        artifact_dir.mkdir(parents=True, exist_ok=True)
        record = BrowserSessionRecord(
            id=session_id,
            workflow_id=command.workflow_id,
            engine=command.engine,
            profile_name=command.profile_name,
            state=BrowserSessionState.STARTING,
            current_url=start_url,
            allowed_origins=normalized_origins,
            observation=None,
            action_count=0,
            trace_path=None,
            created_at=now,
            updated_at=now,
            user_data_dir=str(profile_dir),
            artifact_dir=str(artifact_dir),
            headless=self._default_headless if command.headless is None else command.headless,
        )
        if target_admission is None:
            self._repository.add(record)
        else:
            if self._employer_handoffs is None:
                raise BrowserPolicyError("Employer admission storage is unavailable")
            self._employer_handoffs.reserve_target(target_admission.id, record)
        try:
            launch_data: dict[str, object] = {
                "session_id": session_id,
                "workflow_id": command.workflow_id,
                "engine": command.engine.value,
                "profile_dir": str(profile_dir),
                "artifact_dir": str(artifact_dir),
                "start_url": start_url,
                "current_url": start_url,
                "allowed_origins": normalized_origins,
                "headless": record.headless,
            }
            method = "start_session"
            if provider_scope is not None:
                assert provider_authority is not None
                provider_authority.validate_provider_setup(provider_scope)
                method = "start_provider_setup"
                launch_data["provider_scope"] = provider_scope.model_dump(mode="json")
            if search_scope is not None:
                assert search_authority is not None
                search_authority.validate_search_session(search_scope)
                method = "start_search_session"
                launch_data["search_scope"] = search_scope.model_dump(mode="json")
            if target_admission is not None:
                method = "start_target_session"
                launch_data.update(
                    {
                        "source_session_id": target_admission.context.source_session_id,
                        "source_sequence": target_admission.target.source_sequence,
                        "source_page_fingerprint": target_admission.source_page_fingerprint,
                        "target_reference": target_admission.target.reference,
                        "approved_origin": target_admission.target.origin,
                    }
                )
            result = self._worker.call(method, launch_data)
            observation = BrowserObservation.model_validate(result)
            self._validate_observation(record, observation)
            saved = self._repository.save_observation(
                session_id,
                BrowserSessionState.USER_TAKEOVER
                if provider_scope is not None
                else BrowserSessionState.ACTIVE,
                observation,
            )
            self._save_checkpoint(saved, observation, pending_action=None)
            if target_admission is not None and self._employer_handoffs is not None:
                self._employer_handoffs.finish_admission(target_admission.id, launched=True)
            return _public_snapshot(saved)
        except Exception:
            self._repository.set_state(session_id, BrowserSessionState.FAILED)
            if (
                target_admission is not None
                and self._employer_handoffs is not None
                and self._employer_handoffs.admission(target_admission.id).state == "LAUNCHING"
            ):
                self._employer_handoffs.finish_admission(target_admission.id, launched=False)
            raise

    def get_session(self, session_id: str) -> BrowserSessionSnapshot:
        return _public_snapshot(self._record(session_id))

    def list_sessions(self, workflow_id: str | None = None) -> list[BrowserSessionSnapshot]:
        return self._repository.list_snapshots(workflow_id)

    @_serialize_profile_lifecycle
    def list_profiles(self) -> list[BrowserProfileSnapshot]:
        grouped: dict[tuple[BrowserEngine, str], list[BrowserSessionSnapshot]] = {}
        for snapshot in self._repository.list_snapshots():
            grouped.setdefault((snapshot.engine, snapshot.profile_name.casefold()), []).append(
                snapshot
            )
        profiles: list[BrowserProfileSnapshot] = []
        for (engine, _), history in grouped.items():
            latest = max(history, key=lambda item: item.updated_at)
            spellings = {item.profile_name for item in history}
            origin_sets = {tuple(sorted(item.allowed_origins)) for item in history}
            engine_root = self._browser_data_dir / engine.value
            profile_dir = engine_root / latest.profile_name
            quarantines, quarantine_unsafe = _profile_quarantines(engine_root, latest.profile_name)
            storage_unsafe = (
                (os.path.lexists(engine_root) and _is_reparse_point(engine_root))
                or (
                    os.path.lexists(profile_dir)
                    and (not profile_dir.is_dir() or _is_reparse_point(profile_dir))
                )
                or quarantine_unsafe
            )
            if (
                len(spellings) > 1
                or len(origin_sets) > 1
                or storage_unsafe
                or len(quarantines) > 1
                or (profile_dir.is_dir() and bool(quarantines))
            ):
                profile_state = BrowserProfileState.INCONSISTENT
            elif any(item.state in _ACTIVE_PROFILE_STATES for item in history):
                profile_state = BrowserProfileState.ACTIVE
            elif quarantines:
                profile_state = BrowserProfileState.CLEANUP_PENDING
            elif not profile_dir.is_dir():
                profile_state = BrowserProfileState.RETIRED
            else:
                profile_state = BrowserProfileState.AVAILABLE
            profiles.append(
                BrowserProfileSnapshot(
                    engine=engine,
                    profile_name=latest.profile_name,
                    state=profile_state,
                    allowed_origins=sorted(latest.allowed_origins),
                    session_count=len(history),
                    last_used_at=latest.updated_at,
                    pending_cleanup_id=(
                        quarantines[0][0]
                        if profile_state is BrowserProfileState.CLEANUP_PENDING
                        else None
                    ),
                )
            )
        return sorted(profiles, key=lambda item: item.last_used_at, reverse=True)

    @_serialize_profile_lifecycle
    def preview_profile_retirement(
        self, engine: BrowserEngine, profile_name: str
    ) -> BrowserProfileRetirementPreview:
        history = [
            snapshot
            for snapshot in self._repository.list_snapshots()
            if snapshot.engine is engine
            and snapshot.profile_name.casefold() == profile_name.casefold()
        ]
        if not history:
            raise LookupError(f"Browser profile {profile_name} was not found")
        if any(snapshot.profile_name != profile_name for snapshot in history):
            raise BrowserPolicyError(
                "Browser profile names are case-insensitive; use the exact saved spelling"
            )
        if any(snapshot.state in _ACTIVE_PROFILE_STATES for snapshot in history):
            raise BrowserSessionStateError(f"Browser profile {profile_name} is still active")
        origin_sets = {tuple(sorted(snapshot.allowed_origins)) for snapshot in history}
        if len(origin_sets) != 1:
            raise BrowserPolicyError(
                "Browser profile history is inconsistent; manual review is required"
            )
        engine_root = self._browser_data_dir / engine.value
        if not engine_root.is_dir() or _is_reparse_point(engine_root):
            raise BrowserPolicyError(
                "Browser engine storage is missing or unsafe; manual review is required"
            )
        profile_dir = engine_root / profile_name
        inventory, total_bytes = _profile_inventory(profile_dir)
        inventory_fingerprint = _inventory_fingerprint(inventory)
        latest = max(history, key=lambda item: item.updated_at)
        file_count = sum(1 for _, kind, _, _ in inventory if kind == "file")
        directory_count = sum(1 for _, kind, _, _ in inventory if kind == "directory")
        evidence = {
            "action": "RETIRE_LOCAL_BROWSER_PROFILE",
            "engine": engine.value,
            "profile_name": profile_name,
            "allowed_origins": list(next(iter(origin_sets))),
            "sessions": [
                {
                    "id": snapshot.id,
                    "state": snapshot.state.value,
                    "updated_at": snapshot.updated_at.isoformat(),
                }
                for snapshot in sorted(history, key=lambda item: item.id)
            ],
            "inventory_fingerprint": inventory_fingerprint,
            "file_count": file_count,
            "directory_count": directory_count,
            "total_bytes": total_bytes,
        }
        review_fingerprint = hashlib.sha256(
            json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return BrowserProfileRetirementPreview(
            engine=engine,
            profile_name=profile_name,
            state=BrowserProfileState.AVAILABLE,
            allowed_origins=list(next(iter(origin_sets))),
            session_count=len(history),
            last_used_at=latest.updated_at,
            file_count=file_count,
            directory_count=directory_count,
            total_bytes=total_bytes,
            review_fingerprint=review_fingerprint,
            notice=(
                "Retirement removes only this local browser profile directory. "
                "Historical session evidence remains and the name cannot be silently reused."
            ),
        )

    @_serialize_profile_lifecycle
    def retire_profile(
        self, approval: BrowserProfileRetirementApproval
    ) -> BrowserProfileRetirementResult:
        preview = self.preview_profile_retirement(approval.engine, approval.profile_name)
        if preview.review_fingerprint != approval.expected_review_fingerprint:
            raise BrowserSessionStateError(
                "Browser profile retirement preview is stale; review it again"
            )
        profile_dir = self._browser_data_dir / approval.engine.value / approval.profile_name
        if _is_reparse_point(profile_dir.parent):
            raise BrowserSessionStateError(
                "Browser engine storage changed during retirement; review it again"
            )
        inventory, _ = _profile_inventory(profile_dir)
        expected_inventory = _inventory_fingerprint(inventory)
        cleanup_id = str(uuid4())
        quarantine = _profile_quarantine_path(profile_dir.parent, approval.profile_name, cleanup_id)
        profile_dir.rename(quarantine)
        try:
            quarantined_inventory, _ = _profile_inventory(quarantine)
            if _inventory_fingerprint(quarantined_inventory) != expected_inventory:
                quarantine.rename(profile_dir)
                raise BrowserSessionStateError(
                    "Browser profile changed during retirement; review it again"
                )
            rmtree(quarantine)
        except BrowserSessionStateError:
            raise
        except Exception as error:
            raise BrowserSessionStateError(
                "Browser profile was isolated but cleanup did not finish; manual review is required"
            ) from error
        return BrowserProfileRetirementResult(
            engine=approval.engine,
            profile_name=approval.profile_name,
            removed=True,
            retired_at=utc_now(),
            notice=(
                "Local browser profile data was removed. Historical session evidence was retained."
            ),
        )

    @_serialize_profile_lifecycle
    def preview_profile_cleanup(
        self, engine: BrowserEngine, profile_name: str, cleanup_id: str
    ) -> BrowserProfileCleanupPreview:
        history = [
            snapshot
            for snapshot in self._repository.list_snapshots()
            if snapshot.engine is engine
            and snapshot.profile_name.casefold() == profile_name.casefold()
        ]
        if not history:
            raise LookupError(f"Browser profile {profile_name} was not found")
        if any(snapshot.profile_name != profile_name for snapshot in history):
            raise BrowserPolicyError(
                "Browser profile names are case-insensitive; use the exact saved spelling"
            )
        if any(snapshot.state in _ACTIVE_PROFILE_STATES for snapshot in history):
            raise BrowserSessionStateError(f"Browser profile {profile_name} is still active")
        origin_sets = {tuple(sorted(snapshot.allowed_origins)) for snapshot in history}
        if len(origin_sets) != 1:
            raise BrowserPolicyError(
                "Browser profile history is inconsistent; manual review is required"
            )
        engine_root = self._browser_data_dir / engine.value
        if not engine_root.is_dir() or _is_reparse_point(engine_root):
            raise BrowserPolicyError(
                "Browser engine storage is missing or unsafe; manual review is required"
            )
        profile_dir = engine_root / profile_name
        if os.path.lexists(profile_dir):
            raise BrowserSessionStateError(
                "Browser profile storage is no longer isolated; manual review is required"
            )
        quarantines, unsafe = _profile_quarantines(engine_root, profile_name)
        if unsafe or len(quarantines) != 1 or quarantines[0][0] != cleanup_id:
            raise BrowserPolicyError(
                "Browser profile cleanup evidence is missing or inconsistent; "
                "manual review is required"
            )
        quarantine = quarantines[0][1]
        inventory, total_bytes = _profile_inventory(quarantine)
        inventory_fingerprint = _inventory_fingerprint(inventory)
        latest = max(history, key=lambda item: item.updated_at)
        file_count = sum(1 for _, kind, _, _ in inventory if kind == "file")
        directory_count = sum(1 for _, kind, _, _ in inventory if kind == "directory")
        evidence = {
            "action": "REMOVE_ISOLATED_BROWSER_PROFILE_DATA",
            "engine": engine.value,
            "profile_name": profile_name,
            "cleanup_id": cleanup_id,
            "allowed_origins": list(next(iter(origin_sets))),
            "sessions": [
                {
                    "id": snapshot.id,
                    "state": snapshot.state.value,
                    "updated_at": snapshot.updated_at.isoformat(),
                }
                for snapshot in sorted(history, key=lambda item: item.id)
            ],
            "inventory_fingerprint": inventory_fingerprint,
            "file_count": file_count,
            "directory_count": directory_count,
            "total_bytes": total_bytes,
        }
        review_fingerprint = hashlib.sha256(
            json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return BrowserProfileCleanupPreview(
            engine=engine,
            profile_name=profile_name,
            state=BrowserProfileState.CLEANUP_PENDING,
            allowed_origins=list(next(iter(origin_sets))),
            session_count=len(history),
            last_used_at=latest.updated_at,
            pending_cleanup_id=cleanup_id,
            cleanup_id=cleanup_id,
            file_count=file_count,
            directory_count=directory_count,
            total_bytes=total_bytes,
            review_fingerprint=review_fingerprint,
            notice=(
                "Cleanup removes only the isolated local browser data left by a failed "
                "retirement. Historical session evidence remains."
            ),
        )

    @_serialize_profile_lifecycle
    def cleanup_profile_quarantine(
        self, approval: BrowserProfileCleanupApproval
    ) -> BrowserProfileCleanupResult:
        preview = self.preview_profile_cleanup(
            approval.engine, approval.profile_name, approval.cleanup_id
        )
        if preview.review_fingerprint != approval.expected_review_fingerprint:
            raise BrowserSessionStateError(
                "Browser profile cleanup preview is stale; review it again"
            )
        engine_root = self._browser_data_dir / approval.engine.value
        if _is_reparse_point(engine_root):
            raise BrowserSessionStateError(
                "Browser engine storage changed during cleanup; review it again"
            )
        quarantine = _profile_quarantine_path(
            engine_root, approval.profile_name, approval.cleanup_id
        )
        try:
            rmtree(quarantine)
        except Exception as error:
            if os.path.lexists(quarantine):
                raise BrowserSessionStateError(
                    "Isolated browser profile cleanup did not finish; review it again"
                ) from error
        if os.path.lexists(quarantine):
            raise BrowserSessionStateError(
                "Isolated browser profile cleanup did not finish; review it again"
            )
        return BrowserProfileCleanupResult(
            engine=approval.engine,
            profile_name=approval.profile_name,
            cleanup_id=approval.cleanup_id,
            removed=True,
            cleaned_at=utc_now(),
            notice=(
                "Isolated local browser profile data was removed. Historical session "
                "evidence was retained."
            ),
        )

    def observe(self, session_id: str) -> BrowserSessionSnapshot:
        record = self._active_record(session_id, allow_takeover=True)
        result = self._worker.call("observe", {"session_id": session_id})
        observation = BrowserObservation.model_validate(result)
        self._validate_live_observation(record, observation)
        saved = self._repository.save_observation(session_id, record.state, observation)
        return _public_snapshot(saved)

    @_serialize_profile_lifecycle
    def prepare_operation(
        self, session_id: str, action: BrowserAction, authority: RuntimeOperationAuthority
    ) -> RuntimeOperationPermit:
        """Internal only: capture and validate persisted, exact one-effect authority."""
        self._ensure_no_unresolved_effect(session_id)
        observed = self.observe(session_id)
        try:
            return self._operation_permits.issue(observed, action, authority)
        except OperationPermitError as error:
            raise BrowserPolicyError(str(error)) from None

    @_serialize_profile_lifecycle
    def execute_permitted_action(
        self, session_id: str, action: BrowserAction, permit: RuntimeOperationPermit
    ) -> BrowserActionResult:
        """Consume the exact in-process capability; JSON endpoints cannot invoke this."""
        self._active_record(session_id)
        observed = self.observe(session_id)
        try:
            proof = self._operation_permits.consume(permit, observed, action)
        except OperationPermitError as error:
            raise BrowserPolicyError(str(error)) from None
        return self._execute_action(session_id, action, operation_scope=proof)

    @_serialize_profile_lifecycle
    def consume_confirmed_operation(self, result: BrowserActionResult) -> WorkerOperationScope:
        """One-use internal receipt for this instance's exact confirmed effect."""
        receipt = self._confirmed_operations.pop(result.id, None)
        if receipt is None or receipt[0] != result:
            raise BrowserPolicyError("Exact confirmed operation receipt is unavailable")
        _, scope, operation_id = receipt
        effect = self._external_effects.get(operation_id)
        if (
            scope.expires_at + 120 < utc_now().timestamp()
            or effect is None
            or effect.operation.status is not ExternalEffectStatus.CONFIRMED
            or effect.operation.subject_id != result.session_id
            or len(effect.attempts) != 1
            or effect.attempts[0].id != result.id
            or effect.attempts[0].status is not ExternalEffectStatus.CONFIRMED
            or not result.verified
            or result.error is not None
        ):
            raise BrowserPolicyError("Exact confirmed operation receipt no longer proves dispatch")
        return scope

    @_serialize_profile_lifecycle
    def execute_action(self, session_id: str, action: BrowserAction) -> BrowserActionResult:
        return self._execute_action(session_id, action)

    def _execute_action(
        self,
        session_id: str,
        action: BrowserAction,
        *,
        operation_scope: WorkerOperationScope | None = None,
    ) -> BrowserActionResult:
        record = self._active_record(session_id)
        if is_search_workflow(record.workflow_id) or is_provider_setup(record.workflow_id):
            raise BrowserPolicyError(
                "Saved search sessions are capture-only; browser actions are denied"
            )
        self._ensure_no_unresolved_effect(session_id)
        self._validate_action(record, action, operation_scope=operation_scope)
        source_observation = record.observation
        reconcilable_field_action = self._is_reconcilable_field_action(action)
        upload_intent = self._upload_reconciliation_intent(record, action, source_observation)
        navigation_intent = self._navigation_reconciliation_intent(action, source_observation)
        submission_intent = self._submission_reconciliation_intent(action, source_observation)
        if (
            reconcilable_field_action
            or upload_intent is not None
            or navigation_intent is not None
            or submission_intent is not None
        ) and source_observation is None:
            raise BrowserPolicyError(
                "Reviewed browser execution requires a current browser observation"
            )
        sequence = self._repository.next_action_sequence(session_id)
        action_request = action.model_dump(mode="json")
        effect_key = (
            f"authorized-browser:{operation_scope.authority.operation_id}"
            if operation_scope
            else f"browser:{session_id}:{sequence}"
        )
        ledger_request = action_request.copy()
        if operation_scope:
            ledger_request["runtime_authority"] = operation_scope.model_dump(mode="json")
        # The ledger owns an independent transaction. End the repository's read
        # transaction so SQLite can durably commit admission before worker I/O.
        self._repository.release_transaction()
        try:
            admission = self._external_effects.admit(
                effect_key=effect_key,
                kind=ExternalEffectKind.BROWSER_ACTION,
                subject_type="browser_session",
                subject_id=session_id,
                actor="browser-runtime",
                request=ledger_request,
            )
            operation = self._external_effects.require_fresh(admission).operation
            attempt = self._external_effects.prepare_attempt(
                operation.id,
                provider="playwright",
                target_code=action.kind.value,
                request=ledger_request,
                native_key=effect_key,
            )
            if reconcilable_field_action:
                assert source_observation is not None  # validated before durable admission
                self._external_effects.prepare_browser_field_reconciliation(
                    operation.id,
                    attempt.id,
                    payload={
                        "action_kind": action.kind.value,
                        "verification": action.verification.model_dump(mode="json"),
                        "request_fingerprint": operation.request_fingerprint,
                    },
                    source_page_fingerprint=source_observation.page_fingerprint,
                    actor="browser-runtime",
                )
            elif upload_intent is not None:
                assert source_observation is not None  # validated before durable admission
                self._external_effects.prepare_browser_upload_reconciliation(
                    operation.id,
                    attempt.id,
                    payload={
                        **upload_intent,
                        "request_fingerprint": operation.request_fingerprint,
                    },
                    source_page_fingerprint=source_observation.page_fingerprint,
                    actor="browser-runtime",
                )
            elif navigation_intent is not None:
                assert source_observation is not None  # validated before durable admission
                self._external_effects.prepare_browser_navigation_reconciliation(
                    operation.id,
                    attempt.id,
                    payload={
                        **navigation_intent,
                        "request_fingerprint": operation.request_fingerprint,
                    },
                    source_page_fingerprint=source_observation.page_fingerprint,
                    actor="browser-runtime",
                )
            elif submission_intent is not None:
                assert source_observation is not None  # validated before durable admission
                self._external_effects.prepare_browser_submission_reconciliation(
                    operation.id,
                    attempt.id,
                    payload={
                        **submission_intent,
                        "request_fingerprint": operation.request_fingerprint,
                    },
                    source_page_fingerprint=source_observation.page_fingerprint,
                    actor="browser-runtime",
                )
            self._external_effects.begin_dispatch(operation.id, attempt.id)
        except (ExternalEffectConflictError, ExternalEffectConsumedError) as error:
            if self._external_effects.has_unresolved_subject("browser_session", session_id):
                self._repository.set_state(session_id, BrowserSessionState.USER_TAKEOVER)
            raise BrowserSessionStateError(
                "Browser action admission is already consumed or requires reconciliation"
            ) from error

        try:
            params: dict[str, object] = {"session_id": session_id, "action": action_request}
            if operation_scope:
                params["operation_scope"] = operation_scope.model_dump(mode="json")
            result = self._worker.call(
                "execute_permitted" if operation_scope else "execute",
                params,
                timeout_seconds=max(75, action.timeout_ms / 1_000 + 10),
            )
        except Exception as error:
            self._raise_uncertain_action(
                record,
                action,
                sequence=sequence,
                operation_id=operation.id,
                attempt_id=attempt.id,
                observation=record.observation,
                error_code="WORKER_RESPONSE_UNAVAILABLE",
                cause=error,
            )

        try:
            disposition = BrowserActionDisposition(str(result.get("disposition")))
            observation = BrowserObservation.model_validate(result.get("observation"))
            self._validate_live_observation(record, observation)
        except BrowserPolicyError as error:
            self._raise_uncertain_action(
                record,
                action,
                sequence=sequence,
                operation_id=operation.id,
                attempt_id=attempt.id,
                observation=record.observation,
                error_code="ORIGIN_POLICY_VIOLATION",
                cause=error,
            )
        except Exception as error:
            self._raise_uncertain_action(
                record,
                action,
                sequence=sequence,
                operation_id=operation.id,
                attempt_id=attempt.id,
                observation=record.observation,
                error_code="WORKER_PROTOCOL_INVALID",
                cause=error,
            )

        worker_error = result.get("error_code")
        error_code = worker_error if isinstance(worker_error, str) else None
        valid = result.get("attempts") == 1 and (
            (
                disposition is BrowserActionDisposition.CONFIRMED
                and result.get("verified") is True
                and error_code is None
            )
            or (
                disposition is BrowserActionDisposition.NOT_APPLIED
                and result.get("verified") is False
                and error_code == "PRECONDITION_FAILED"
            )
            or (
                disposition is BrowserActionDisposition.UNCERTAIN
                and result.get("verified") is False
                and error_code
                in {
                    "ACTION_EXECUTION_UNCERTAIN",
                    "POSTCONDITION_UNVERIFIED",
                    "PRECONDITION_PROOF_UNAVAILABLE",
                }
            )
        )
        if not valid:
            self._raise_uncertain_action(
                record,
                action,
                sequence=sequence,
                operation_id=operation.id,
                attempt_id=attempt.id,
                observation=observation,
                error_code="WORKER_PROTOCOL_INVALID",
            )
        if disposition is BrowserActionDisposition.UNCERTAIN:
            self._raise_uncertain_action(
                record,
                action,
                sequence=sequence,
                operation_id=operation.id,
                attempt_id=attempt.id,
                observation=observation,
                error_code=error_code or "ACTION_EXECUTION_UNCERTAIN",
            )

        action_result = BrowserActionResult(
            id=attempt.id,
            session_id=session_id,
            sequence=sequence,
            action=action,
            verified=disposition is BrowserActionDisposition.CONFIRMED,
            attempts=1,
            observation=observation,
            error=error_code,
            created_at=datetime.now(UTC),
        )
        try:
            self._repository.add_action(action_result)
        except Exception as error:
            self._raise_uncertain_action(
                record,
                action,
                sequence=sequence,
                operation_id=operation.id,
                attempt_id=attempt.id,
                observation=observation,
                error_code="LOCAL_EVIDENCE_PERSIST_FAILED",
                cause=error,
                persist_action=False,
            )
        updated = self._record(session_id)
        try:
            self._save_checkpoint(updated, observation, pending_action=None)
        except Exception:
            # The durable action row is authoritative, but pause subsequent
            # automation when the secondary recovery checkpoint could not advance.
            self._repository.set_state(session_id, BrowserSessionState.USER_TAKEOVER)
        if disposition is BrowserActionDisposition.CONFIRMED:
            self._external_effects.finish(
                operation.id,
                attempt.id,
                status=ExternalEffectStatus.CONFIRMED,
                result_reference=f"browser-action:{attempt.id}",
                result={
                    "verified": True,
                    "page_fingerprint": observation.page_fingerprint,
                },
            )
        else:
            self._external_effects.finish(
                operation.id,
                attempt.id,
                status=ExternalEffectStatus.FAILED,
                error_code="PRECONDITION_FAILED",
            )
        if operation_scope is not None and disposition is BrowserActionDisposition.CONFIRMED:
            self._confirmed_operations = {
                key: value
                for key, value in self._confirmed_operations.items()
                if value[1].expires_at + 120 > utc_now().timestamp()
            }
            self._confirmed_operations[action_result.id] = (
                action_result,
                operation_scope,
                operation.id,
            )
        return action_result

    @_serialize_profile_lifecycle
    def takeover(self, session_id: str) -> BrowserSessionSnapshot:
        self._active_record(session_id)
        return _public_snapshot(
            self._repository.set_state(session_id, BrowserSessionState.USER_TAKEOVER)
        )

    @_serialize_profile_lifecycle
    def resume(self, session_id: str) -> BrowserSessionSnapshot:
        record = self._record(session_id)
        if is_provider_setup(record.workflow_id):
            raise BrowserPolicyError("Provider sign-in is manual only")
        if record.state is not BrowserSessionState.USER_TAKEOVER:
            raise BrowserSessionStateError("Browser session is not in user takeover")
        self._ensure_no_unresolved_effect(session_id)
        result = self._worker.call("observe", {"session_id": session_id})
        observation = BrowserObservation.model_validate(result)
        self._validate_live_observation(record, observation)
        saved = self._repository.save_observation(
            session_id, BrowserSessionState.ACTIVE, observation
        )
        self._save_checkpoint(saved, observation, pending_action=None)
        return _public_snapshot(saved)

    @_serialize_profile_lifecycle
    def restart(self, session_id: str) -> BrowserSessionSnapshot:
        if is_search_workflow(self._record(session_id).workflow_id) or is_provider_setup(
            self._record(session_id).workflow_id
        ):
            raise BrowserPolicyError("Saved search restart requires a fresh native review")
        if self._employer_handoffs is not None and self._employer_handoffs.is_private_session(
            session_id
        ):
            raise BrowserPolicyError("Private target recovery requires a fresh admission")
        self._active_record(session_id, allow_takeover=True)
        self._ensure_no_unresolved_effect(session_id)
        result = self._worker.call("restart_session", {"session_id": session_id})
        observation = BrowserObservation.model_validate(result)
        self._validate_live_observation(self._record(session_id), observation)
        saved = self._repository.save_observation(
            session_id, BrowserSessionState.ACTIVE, observation
        )
        self._save_checkpoint(saved, observation, pending_action=None)
        return _public_snapshot(saved)

    @_serialize_profile_lifecycle
    def stop(self, session_id: str) -> BrowserSessionSnapshot:
        record = self._active_record(session_id, allow_takeover=True)
        try:
            result = self._worker.call("stop_session", {"session_id": session_id})
            trace_path = str(result["trace_path"]) if result.get("trace_path") else None
            stopped = self._repository.set_state(
                session_id, BrowserSessionState.STOPPED, trace_path=trace_path
            )
            if record.observation is not None:
                self._save_checkpoint(stopped, record.observation, pending_action=None)
            return _public_snapshot(stopped)
        finally:
            rmtree(Path(record.artifact_dir) / "staged-uploads", ignore_errors=True)

    def list_actions(self, session_id: str) -> list[BrowserActionResult]:
        self._record(session_id)
        return self._repository.list_actions(session_id)

    def preview_field_reconciliation(
        self, session_id: str, operation_id: str
    ) -> BrowserFieldReconciliationPreview:
        preview, _observation, _evidence = self._prove_field_reconciliation(
            session_id, operation_id
        )
        return preview

    def approve_field_reconciliation(
        self,
        session_id: str,
        approval: BrowserFieldReconciliationApproval,
    ) -> BrowserFieldReconciliationResult:
        preview, observation, evidence = self._prove_field_reconciliation(
            session_id, approval.operation_id
        )
        if preview.review_fingerprint != approval.expected_review_fingerprint:
            raise BrowserReconciliationUnprovenError(
                "Browser field reconciliation changed after review"
            )
        saved = self._repository.save_observation(
            session_id, BrowserSessionState.USER_TAKEOVER, observation
        )
        self._save_checkpoint(saved, observation, pending_action=None)
        try:
            effect = self._external_effects.reconcile_browser_field(
                preview.operation_id,
                preview.attempt_id,
                evidence_reference=f"browser-action:{preview.attempt_id}",
                evidence=evidence,
                page_fingerprint=observation.page_fingerprint,
            )
        except (ExternalEffectConflictError, ValueError) as error:
            raise BrowserReconciliationUnprovenError(
                "Browser field reconciliation ownership changed"
            ) from error
        reconciliation = effect.reconciliation
        if (
            reconciliation is None
            or reconciliation.status is not ExternalEffectReconciliationStatus.CONFIRMED_APPLIED
            or reconciliation.reconciled_at is None
        ):  # pragma: no cover - repository contract
            raise RuntimeError("Browser field reconciliation did not become durable")
        return BrowserFieldReconciliationResult(
            operation_id=preview.operation_id,
            attempt_id=preview.attempt_id,
            session_id=session_id,
            action_kind=preview.action_kind,
            page_fingerprint=observation.page_fingerprint,
            reconciliation_kind=ExternalEffectReconciliationKind.BROWSER_FIELD_VALUE_CONFIRMED.value,
            reconciled_at=reconciliation.reconciled_at,
            notice=(
                "The exact reviewed field postcondition was observed and recorded. "
                "The original uncertain attempt remains immutable and was not retried."
            ),
        )

    def preview_navigation_reconciliation(
        self, session_id: str, operation_id: str
    ) -> BrowserNavigationReconciliationPreview:
        preview, _observation, _evidence = self._prove_navigation_reconciliation(
            session_id, operation_id
        )
        return preview

    def approve_navigation_reconciliation(
        self,
        session_id: str,
        approval: BrowserNavigationReconciliationApproval,
    ) -> BrowserNavigationReconciliationResult:
        preview, observation, evidence = self._prove_navigation_reconciliation(
            session_id, approval.operation_id
        )
        if preview.review_fingerprint != approval.expected_review_fingerprint:
            raise BrowserReconciliationUnprovenError(
                "Browser navigation reconciliation changed after review"
            )
        saved = self._repository.save_observation(
            session_id, BrowserSessionState.USER_TAKEOVER, observation
        )
        self._save_checkpoint(saved, observation, pending_action=None)
        try:
            effect = self._external_effects.reconcile_browser_navigation(
                preview.operation_id,
                preview.attempt_id,
                evidence_reference=f"browser-action:{preview.attempt_id}",
                evidence=evidence,
                page_fingerprint=observation.page_fingerprint,
            )
        except (ExternalEffectConflictError, ValueError) as error:
            raise BrowserReconciliationUnprovenError(
                "Browser navigation reconciliation ownership changed"
            ) from error
        reconciliation = effect.reconciliation
        if (
            reconciliation is None
            or reconciliation.status is not ExternalEffectReconciliationStatus.CONFIRMED_APPLIED
            or reconciliation.reconciled_at is None
        ):  # pragma: no cover - repository contract
            raise RuntimeError("Browser navigation reconciliation did not become durable")
        return BrowserNavigationReconciliationResult(
            operation_id=preview.operation_id,
            attempt_id=preview.attempt_id,
            session_id=session_id,
            navigation_scope=preview.navigation_scope,
            source_page_type=preview.source_page_type,
            result_page_type=preview.result_page_type,
            result_page_fingerprint=observation.page_fingerprint,
            reconciliation_kind=(
                ExternalEffectReconciliationKind.BROWSER_NAVIGATION_CONFIRMED.value
            ),
            reconciled_at=reconciliation.reconciled_at,
            notice=(
                (
                    "A recognized later Greenhouse form stage was observed and recorded. "
                    if preview.navigation_scope == "GREENHOUSE_STAGE"
                    else "The exact reviewed URL target was observed and recorded. "
                )
                + "The original uncertain navigation remains immutable and was not retried."
            ),
        )

    def preview_upload_reconciliation(
        self, session_id: str, operation_id: str
    ) -> BrowserUploadReconciliationPreview:
        preview, _observation, _evidence = self._prove_upload_reconciliation(
            session_id, operation_id
        )
        return preview

    def approve_upload_reconciliation(
        self,
        session_id: str,
        approval: BrowserUploadReconciliationApproval,
    ) -> BrowserUploadReconciliationResult:
        preview, observation, evidence = self._prove_upload_reconciliation(
            session_id, approval.operation_id
        )
        if preview.review_fingerprint != approval.expected_review_fingerprint:
            raise BrowserReconciliationUnprovenError(
                "Browser upload reconciliation changed after review"
            )
        saved = self._repository.save_observation(
            session_id, BrowserSessionState.USER_TAKEOVER, observation
        )
        self._save_checkpoint(saved, observation, pending_action=None)
        try:
            effect = self._external_effects.reconcile_browser_upload(
                preview.operation_id,
                preview.attempt_id,
                evidence_reference=f"browser-action:{preview.attempt_id}",
                evidence=evidence,
                page_fingerprint=observation.page_fingerprint,
            )
        except (ExternalEffectConflictError, ValueError) as error:
            raise BrowserReconciliationUnprovenError(
                "Browser upload reconciliation ownership changed"
            ) from error
        reconciliation = effect.reconciliation
        if (
            reconciliation is None
            or reconciliation.status is not ExternalEffectReconciliationStatus.CONFIRMED_APPLIED
            or reconciliation.reconciled_at is None
        ):  # pragma: no cover - repository contract
            raise RuntimeError("Browser upload reconciliation did not become durable")
        return BrowserUploadReconciliationResult(
            operation_id=preview.operation_id,
            attempt_id=preview.attempt_id,
            session_id=session_id,
            file_name=preview.file_name,
            page_type=preview.page_type,
            result_page_fingerprint=observation.page_fingerprint,
            reconciliation_kind=ExternalEffectReconciliationKind.BROWSER_UPLOAD_CONFIRMED.value,
            reconciled_at=reconciliation.reconciled_at,
            notice=(
                "The exact reviewed filename is observed on the same Greenhouse form stage. "
                "The original uncertain upload remains immutable and was not retried."
            ),
        )

    def preview_submission_reconciliation(
        self, session_id: str, operation_id: str
    ) -> BrowserSubmissionReconciliationPreview:
        preview, _observation, _evidence = self._prove_submission_reconciliation(
            session_id, operation_id
        )
        return preview

    def approve_submission_reconciliation(
        self,
        session_id: str,
        approval: BrowserSubmissionReconciliationApproval,
    ) -> BrowserSubmissionReconciliationResult:
        preview, observation, evidence = self._prove_submission_reconciliation(
            session_id, approval.operation_id
        )
        if preview.review_fingerprint != approval.expected_review_fingerprint:
            raise BrowserReconciliationUnprovenError(
                "Browser submission reconciliation changed after review"
            )
        saved = self._repository.save_observation(
            session_id, BrowserSessionState.USER_TAKEOVER, observation
        )
        self._save_checkpoint(saved, observation, pending_action=None)
        try:
            effect = self._external_effects.reconcile_browser_submission(
                preview.operation_id,
                preview.attempt_id,
                evidence_reference=f"browser-action:{preview.attempt_id}",
                evidence=evidence,
                page_fingerprint=observation.page_fingerprint,
            )
        except (ExternalEffectConflictError, ValueError) as error:
            raise BrowserReconciliationUnprovenError(
                "Browser submission reconciliation ownership changed"
            ) from error
        reconciliation = effect.reconciliation
        if (
            reconciliation is None
            or reconciliation.status is not ExternalEffectReconciliationStatus.CONFIRMED_APPLIED
            or reconciliation.reconciled_at is None
        ):  # pragma: no cover - repository contract
            raise RuntimeError("Browser submission reconciliation did not become durable")
        return BrowserSubmissionReconciliationResult(
            operation_id=preview.operation_id,
            attempt_id=preview.attempt_id,
            session_id=session_id,
            source_page_type=preview.source_page_type,
            result_page_type=preview.result_page_type,
            result_page_fingerprint=observation.page_fingerprint,
            reconciliation_kind=(
                ExternalEffectReconciliationKind.BROWSER_SUBMISSION_CONFIRMED.value
            ),
            reconciled_at=reconciliation.reconciled_at,
            notice=(
                "An identifier-backed Greenhouse confirmation was observed and recorded. "
                "The original uncertain submission remains immutable and was not retried."
            ),
        )

    def stage_encrypted_upload(
        self,
        session_id: str,
        *,
        version_id: str,
        encrypted_path: str,
        file_name: str,
        expected_sha256: str,
    ) -> str:
        record = self._active_record(session_id)
        source = Path(encrypted_path).resolve()
        safe_name = Path(file_name).name
        if not source.is_file() or not source.is_relative_to(self._browser_data_dir.parent):
            raise BrowserPolicyError("Encrypted document is outside the approved runtime directory")
        if not safe_name or safe_name != file_name:
            raise BrowserPolicyError("Upload filename must not contain a path")
        upload_dir = (Path(record.artifact_dir) / "staged-uploads").resolve()
        if not upload_dir.is_relative_to(Path(record.artifact_dir).resolve()):
            raise BrowserPolicyError("Upload staging directory escaped the browser session")
        destination = upload_dir / safe_name
        plaintext = self._cipher.decrypt_bytes(
            source.read_text(encoding="ascii"),
            context=f"document:{version_id}:file",
        )
        if (
            len(expected_sha256) != 64
            or any(value not in "0123456789abcdef" for value in expected_sha256)
            or hashlib.sha256(plaintext).hexdigest() != expected_sha256
        ):
            raise BrowserPolicyError("Immutable upload bytes do not match the reviewed document")
        upload_dir.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(plaintext)
        return str(destination)

    def clear_staged_uploads(self, session_id: str) -> None:
        record = self._record(session_id)
        rmtree(Path(record.artifact_dir) / "staged-uploads", ignore_errors=True)

    def _record(self, session_id: str) -> BrowserSessionRecord:
        record = self._repository.get_record(session_id)
        if record is None:
            raise LookupError(f"Browser session {session_id} was not found")
        return record

    def _prove_submission_reconciliation(
        self, session_id: str, operation_id: str
    ) -> tuple[
        BrowserSubmissionReconciliationPreview,
        BrowserObservation,
        dict[str, object],
    ]:
        session = self._record(session_id)
        if session.state is not BrowserSessionState.USER_TAKEOVER:
            raise BrowserSessionStateError(
                "Browser submission reconciliation requires user takeover"
            )
        effect = self._external_effects.get(operation_id)
        if (
            effect is None
            or effect.operation.kind is not ExternalEffectKind.BROWSER_ACTION
            or effect.operation.subject_type != "browser_session"
            or effect.operation.subject_id != session_id
            or effect.operation.status is not ExternalEffectStatus.UNCERTAIN
            or effect.reconciliation is None
            or effect.reconciliation.kind
            is not ExternalEffectReconciliationKind.BROWSER_SUBMISSION_CONFIRMED
            or effect.reconciliation.status is not ExternalEffectReconciliationStatus.AVAILABLE
            or effect.reconciliation.policy_version
            != ExternalEffectService.SUBMISSION_RECONCILIATION_POLICY_VERSION
            or len(effect.attempts) != 1
        ):
            raise BrowserReconciliationUnprovenError(
                "External effect is not an available uncertain reviewed submission"
            )
        attempt = effect.attempts[0]
        intent = effect.reconciliation
        if (
            attempt.id != intent.attempt_id
            or attempt.status is not ExternalEffectStatus.UNCERTAIN
            or attempt.provider != "playwright"
            or attempt.request_fingerprint != effect.operation.request_fingerprint
        ):
            raise BrowserReconciliationUnprovenError(
                "Uncertain browser submission attempt does not match its durable intent"
            )
        actions = [
            item for item in self._repository.list_actions(session_id) if item.id == attempt.id
        ]
        if len(actions) != 1:
            raise BrowserReconciliationUnprovenError(
                "Uncertain reviewed submission has no unique local action evidence"
            )
        action_result = actions[0]
        action = action_result.action
        try:
            payload = self._external_effects.browser_submission_reconciliation_payload(intent)
        except ValueError:
            raise BrowserReconciliationUnprovenError(
                "Encrypted browser submission reconciliation intent is invalid"
            ) from None
        if set(payload) != {
            "action_kind",
            "control_key",
            "locator",
            "portal",
            "portal_adapter_version",
            "postcondition",
            "request_fingerprint",
            "source_form_review_fingerprint",
            "source_origin",
            "source_page_type",
            "source_stage",
        }:
            raise BrowserReconciliationUnprovenError(
                "Encrypted browser submission reconciliation intent is invalid"
            )
        catalog = PortalCatalog()
        definition = catalog.get(PortalKind.GREENHOUSE)
        try:
            action_kind = BrowserActionKind(str(payload["action_kind"]))
            locator_value = payload["locator"]
            if not isinstance(locator_value, dict):
                raise ValueError
            locator = SemanticLocator.model_validate(locator_value)
            source_stage = GreenhouseFormStage(str(payload["source_stage"]))
            source_page_type = str(payload["source_page_type"])
            source_origin = str(payload["source_origin"])
            source_form_review = str(payload["source_form_review_fingerprint"])
            control_key = str(payload["control_key"])
            source_assessment = GreenhouseFormContractService().assess(action_result.observation)
        except (TypeError, ValueError, GreenhouseFormContractError):
            raise BrowserReconciliationUnprovenError(
                "Encrypted browser submission reconciliation intent is invalid"
            ) from None
        expected_precondition = BrowserVerification(
            kind=VerificationKind.LOCATOR_VISIBLE,
            locator=locator,
        )
        source_controls = [
            item
            for item in source_assessment.controls
            if item.control_key == control_key
            and item.action is GreenhouseFormAction.FINAL_SUBMISSION_GATE
            and item.control_kind is BrowserControlKind.BUTTON
        ]
        source_observed = [
            item
            for item in action_result.observation.controls
            if item.control_key == control_key
            and item.locator == locator
            and item.kind is BrowserControlKind.BUTTON
        ]
        if (
            action_kind is not BrowserActionKind.CLICK
            or action.kind is not action_kind
            or action.locator != locator
            or action.preconditions != [expected_precondition]
            or action.intended_result != _GREENHOUSE_SUBMISSION_INTENT
            or action.verification.kind is not VerificationKind.NONE
            or action.permission is not BrowserPermission.ELEVATED
            or action.confirmation is not ConfirmationState.CONFIRMED
            or action.sensitive_value
            or action.file_path is not None
            or action.value is not None
            or action.url is not None
            or action.coordinates is not None
            or action_result.verified
            or action_result.error is None
            or attempt.target_code != BrowserActionKind.CLICK.value
            or payload["request_fingerprint"] != effect.operation.request_fingerprint
            or payload["portal"] != PortalKind.GREENHOUSE.value
            or payload["portal_adapter_version"] != definition.adapter_version
            or payload["postcondition"] != "IDENTIFIER_BACKED_CONFIRMATION"
            or action_result.observation.page_fingerprint != intent.source_page_fingerprint
            or action_result.observation.origin != source_origin
            or action_result.observation.page_type != source_page_type
            or source_assessment.page_type != source_page_type
            or source_page_type != "SUBMISSION_REVIEW"
            or source_assessment.stage is not GreenhouseFormStage.REVIEW
            or source_assessment.stage is not source_stage
            or source_assessment.review_fingerprint != source_form_review
            or not control_key
            or len(control_key) > 200
            or len(source_controls) != 1
            or len(source_observed) != 1
        ):
            raise BrowserReconciliationUnprovenError(
                "Uncertain browser action is outside the reviewed submission contract"
            )
        try:
            observation = BrowserObservation.model_validate(
                self._worker.call("observe", {"session_id": session_id}, timeout_seconds=75)
            )
            self._validate_live_observation(session, observation)
            assessment = GreenhouseFormContractService().assess(observation)
            labels = [
                str(value)
                for observed in observation.controls
                for value in (observed.label, observed.text)
                if value
            ]
            match = catalog.identify(
                url=observation.url,
                page_type=observation.page_type,
                visible_text=observation.visible_text,
                control_labels=labels,
                page_fingerprint=observation.page_fingerprint,
            )
            identifier = confirmation_identifier(observation.visible_text)
        except (
            TypeError,
            ValueError,
            BrowserPolicyError,
            GreenhouseFormContractError,
            PortalCatalogError,
        ):
            raise BrowserReconciliationUnprovenError(
                "Current page does not prove a recognized reviewed submission result"
            ) from None
        if (
            observation.origin != source_origin
            or observation.page_fingerprint == intent.source_page_fingerprint
            or assessment.page_type != observation.page_type
            or assessment.stage is not GreenhouseFormStage.CONFIRMATION
            or match.portal is not PortalKind.GREENHOUSE
            or match.capability is not PortalCapability.CONFIRMATION
            or match.page_type != observation.page_type
            or identifier is None
            or not catalog.verify_confirmation(
                PortalKind.GREENHOUSE,
                page_type=match.page_type,
                visible_text=observation.visible_text,
                confirmation_identifier=identifier,
            )
        ):
            raise BrowserReconciliationUnprovenError(
                "Current page does not prove an identifier-backed Greenhouse confirmation"
            )
        identifier_fingerprint = self._external_effects.request_fingerprint(
            {"portal": PortalKind.GREENHOUSE.value, "identifier": identifier}
        )
        evidence: dict[str, object] = {
            "policy_version": ExternalEffectService.SUBMISSION_RECONCILIATION_POLICY_VERSION,
            "operation_id": effect.operation.id,
            "attempt_id": attempt.id,
            "session_id": session_id,
            "action_kind": action_kind.value,
            "control_key": control_key,
            "request_fingerprint": effect.operation.request_fingerprint,
            "source_page_fingerprint": intent.source_page_fingerprint,
            "source_page_type": source_page_type,
            "source_stage": source_stage.value,
            "result_page_fingerprint": observation.page_fingerprint,
            "result_page_type": observation.page_type,
            "result_stage": assessment.stage.value,
            "origin": observation.origin,
            "portal": match.portal.value,
            "portal_adapter_version": definition.adapter_version,
            "confirmation_identifier_fingerprint": identifier_fingerprint,
        }
        review_fingerprint = self._external_effects.request_fingerprint(evidence)
        return (
            BrowserSubmissionReconciliationPreview(
                operation_id=effect.operation.id,
                attempt_id=attempt.id,
                session_id=session_id,
                source_page_type=source_page_type,
                result_page_type=observation.page_type,
                result_page_fingerprint=observation.page_fingerprint,
                review_fingerprint=review_fingerprint,
                notice=(
                    "An identifier-backed Greenhouse confirmation is currently observed. "
                    "Approval records reconciliation without submitting again."
                ),
            ),
            observation,
            evidence,
        )

    def _prove_upload_reconciliation(
        self, session_id: str, operation_id: str
    ) -> tuple[
        BrowserUploadReconciliationPreview,
        BrowserObservation,
        dict[str, object],
    ]:
        session = self._record(session_id)
        if session.state is not BrowserSessionState.USER_TAKEOVER:
            raise BrowserSessionStateError("Browser upload reconciliation requires user takeover")
        effect = self._external_effects.get(operation_id)
        if (
            effect is None
            or effect.operation.kind is not ExternalEffectKind.BROWSER_ACTION
            or effect.operation.subject_type != "browser_session"
            or effect.operation.subject_id != session_id
            or effect.operation.status is not ExternalEffectStatus.UNCERTAIN
            or effect.reconciliation is None
            or effect.reconciliation.kind
            is not ExternalEffectReconciliationKind.BROWSER_UPLOAD_CONFIRMED
            or effect.reconciliation.status is not ExternalEffectReconciliationStatus.AVAILABLE
            or effect.reconciliation.policy_version
            != ExternalEffectService.UPLOAD_RECONCILIATION_POLICY_VERSION
            or len(effect.attempts) != 1
        ):
            raise BrowserReconciliationUnprovenError(
                "External effect is not an available uncertain reviewed upload"
            )
        attempt = effect.attempts[0]
        intent = effect.reconciliation
        if (
            attempt.id != intent.attempt_id
            or attempt.status is not ExternalEffectStatus.UNCERTAIN
            or attempt.provider != "playwright"
            or attempt.request_fingerprint != effect.operation.request_fingerprint
        ):
            raise BrowserReconciliationUnprovenError(
                "Uncertain browser upload attempt does not match its durable intent"
            )
        actions = [
            item for item in self._repository.list_actions(session_id) if item.id == attempt.id
        ]
        if len(actions) != 1:
            raise BrowserReconciliationUnprovenError(
                "Uncertain reviewed upload has no unique local action evidence"
            )
        action_result = actions[0]
        action = action_result.action
        try:
            payload = self._external_effects.browser_upload_reconciliation_payload(intent)
        except ValueError:
            raise BrowserReconciliationUnprovenError(
                "Encrypted browser upload reconciliation intent is invalid"
            ) from None
        if set(payload) != {
            "action_kind",
            "control_key",
            "expected_file_bytes",
            "expected_file_name",
            "expected_file_sha256",
            "locator",
            "request_fingerprint",
            "source_form_review_fingerprint",
            "source_origin",
            "source_page_type",
            "source_stage",
            "source_upload_status_fingerprint",
        }:
            raise BrowserReconciliationUnprovenError(
                "Encrypted browser upload reconciliation intent is invalid"
            )
        try:
            action_kind = BrowserActionKind(str(payload["action_kind"]))
            locator_value = payload["locator"]
            if not isinstance(locator_value, dict):
                raise ValueError
            locator = SemanticLocator.model_validate(locator_value)
            source_stage = GreenhouseFormStage(str(payload["source_stage"]))
            source_page_type = str(payload["source_page_type"])
            source_origin = str(payload["source_origin"])
            source_form_review = str(payload["source_form_review_fingerprint"])
            source_upload_fingerprint = str(payload["source_upload_status_fingerprint"])
            control_key = str(payload["control_key"])
            file_name = str(payload["expected_file_name"])
            file_sha256 = str(payload["expected_file_sha256"])
            file_bytes_value = payload["expected_file_bytes"]
            if isinstance(file_bytes_value, bool) or not isinstance(file_bytes_value, int):
                raise ValueError
            file_bytes = file_bytes_value
            source_assessment = GreenhouseFormContractService().assess(action_result.observation)
            source_upload_names = self._bounded_upload_names(
                action_result.observation.upload_status
            )
        except (TypeError, ValueError, GreenhouseFormContractError):
            raise BrowserReconciliationUnprovenError(
                "Encrypted browser upload reconciliation intent is invalid"
            ) from None
        expected_precondition = BrowserVerification(
            kind=VerificationKind.LOCATOR_VISIBLE,
            locator=locator,
        )
        source_controls = [
            item
            for item in source_assessment.controls
            if item.control_key == control_key
            and item.action is GreenhouseFormAction.REVIEW_DOCUMENT_UPLOAD
            and item.control_kind is BrowserControlKind.FILE_UPLOAD
        ]
        source_observed = [
            item
            for item in action_result.observation.controls
            if item.control_key == control_key and item.locator == locator
        ]
        if (
            action_kind is not BrowserActionKind.UPLOAD
            or action.kind is not action_kind
            or action.locator != locator
            or action.preconditions != [expected_precondition]
            or action.intended_result != _GREENHOUSE_UPLOAD_INTENT
            or action.verification.kind is not VerificationKind.NONE
            or action.permission is not BrowserPermission.ELEVATED
            or action.confirmation is not ConfirmationState.CONFIRMED
            or not action.sensitive_value
            or action.file_path is not None
            or action.value is not None
            or action.url is not None
            or action.coordinates is not None
            or action_result.verified
            or action_result.error is None
            or attempt.target_code != BrowserActionKind.UPLOAD.value
            or payload["request_fingerprint"] != effect.operation.request_fingerprint
            or action_result.observation.page_fingerprint != intent.source_page_fingerprint
            or action_result.observation.origin != source_origin
            or action_result.observation.page_type != source_page_type
            or source_assessment.page_type != source_page_type
            or source_assessment.stage is not source_stage
            or source_assessment.review_fingerprint != source_form_review
            or self._external_effects.request_fingerprint(source_upload_names)
            != source_upload_fingerprint
            or file_name in source_upload_names
            or not file_name
            or len(file_name) > 255
            or Path(file_name).name != file_name
            or Path(file_name).suffix.casefold() not in _GREENHOUSE_DOCUMENT_SUFFIXES
            or len(file_sha256) != 64
            or any(value not in "0123456789abcdef" for value in file_sha256)
            or file_bytes < 0
            or not control_key
            or len(control_key) > 200
            or len(source_controls) != 1
            or len(source_observed) != 1
        ):
            raise BrowserReconciliationUnprovenError(
                "Uncertain browser action is outside the reviewed upload contract"
            )
        try:
            observation = BrowserObservation.model_validate(
                self._worker.call("observe", {"session_id": session_id}, timeout_seconds=75)
            )
            self._validate_live_observation(session, observation)
            assessment = GreenhouseFormContractService().assess(observation)
            result_upload_names = self._bounded_upload_names(observation.upload_status)
        except (TypeError, ValueError, BrowserPolicyError, GreenhouseFormContractError):
            raise BrowserReconciliationUnprovenError(
                "Current page does not prove a recognized reviewed upload result"
            ) from None
        if (
            observation.origin != source_origin
            or observation.page_type != source_page_type
            or assessment.page_type != source_page_type
            or assessment.stage is not source_stage
            or observation.page_fingerprint == intent.source_page_fingerprint
            or result_upload_names.count(file_name) != 1
        ):
            raise BrowserReconciliationUnprovenError(
                "Current page does not prove the reviewed filename on the same Greenhouse stage"
            )
        evidence: dict[str, object] = {
            "policy_version": ExternalEffectService.UPLOAD_RECONCILIATION_POLICY_VERSION,
            "operation_id": effect.operation.id,
            "attempt_id": attempt.id,
            "session_id": session_id,
            "action_kind": action_kind.value,
            "control_key": control_key,
            "request_fingerprint": effect.operation.request_fingerprint,
            "source_page_fingerprint": intent.source_page_fingerprint,
            "source_page_type": source_page_type,
            "source_stage": source_stage.value,
            "source_upload_status_fingerprint": source_upload_fingerprint,
            "result_page_fingerprint": observation.page_fingerprint,
            "result_page_type": observation.page_type,
            "result_stage": assessment.stage.value,
            "result_upload_status_fingerprint": self._external_effects.request_fingerprint(
                result_upload_names
            ),
            "expected_file_name": file_name,
            "expected_file_sha256": file_sha256,
            "expected_file_bytes": file_bytes,
            "origin": observation.origin,
        }
        review_fingerprint = self._external_effects.request_fingerprint(evidence)
        return (
            BrowserUploadReconciliationPreview(
                operation_id=effect.operation.id,
                attempt_id=attempt.id,
                session_id=session_id,
                file_name=file_name,
                page_type=observation.page_type,
                result_page_fingerprint=observation.page_fingerprint,
                review_fingerprint=review_fingerprint,
                notice=(
                    "The exact reviewed filename is currently observed on the same Greenhouse "
                    "form stage. Approval records local reconciliation without uploading again."
                ),
            ),
            observation,
            evidence,
        )

    def _prove_navigation_reconciliation(
        self, session_id: str, operation_id: str
    ) -> tuple[
        BrowserNavigationReconciliationPreview,
        BrowserObservation,
        dict[str, object],
    ]:
        session = self._record(session_id)
        if session.state is not BrowserSessionState.USER_TAKEOVER:
            raise BrowserSessionStateError(
                "Browser navigation reconciliation requires user takeover"
            )
        effect = self._external_effects.get(operation_id)
        if (
            effect is None
            or effect.operation.kind is not ExternalEffectKind.BROWSER_ACTION
            or effect.operation.subject_type != "browser_session"
            or effect.operation.subject_id != session_id
            or effect.operation.status is not ExternalEffectStatus.UNCERTAIN
            or effect.reconciliation is None
            or effect.reconciliation.kind
            is not ExternalEffectReconciliationKind.BROWSER_NAVIGATION_CONFIRMED
            or effect.reconciliation.status is not ExternalEffectReconciliationStatus.AVAILABLE
            or effect.reconciliation.policy_version
            != ExternalEffectService.NAVIGATION_RECONCILIATION_POLICY_VERSION
            or len(effect.attempts) != 1
        ):
            raise BrowserReconciliationUnprovenError(
                "External effect is not an available uncertain reviewed navigation"
            )
        attempt = effect.attempts[0]
        intent = effect.reconciliation
        if (
            attempt.id != intent.attempt_id
            or attempt.status is not ExternalEffectStatus.UNCERTAIN
            or attempt.provider != "playwright"
        ):
            raise BrowserReconciliationUnprovenError(
                "Uncertain browser navigation attempt does not match its durable intent"
            )
        actions = [
            item for item in self._repository.list_actions(session_id) if item.id == attempt.id
        ]
        if len(actions) != 1:
            raise BrowserReconciliationUnprovenError(
                "Uncertain reviewed navigation has no unique local action evidence"
            )
        action_result = actions[0]
        action = action_result.action
        try:
            payload = self._external_effects.browser_navigation_reconciliation_payload(intent)
        except ValueError:
            raise BrowserReconciliationUnprovenError(
                "Encrypted browser navigation reconciliation intent is invalid"
            ) from None
        exact_url_keys = {
            "action_kind",
            "navigation_scope",
            "postcondition",
            "request_fingerprint",
            "source_origin",
            "source_page_type",
            "source_url",
            "target_origin",
            "target_url",
        }
        if set(payload) == exact_url_keys:
            try:
                action_kind = BrowserActionKind(str(payload["action_kind"]))
                navigation_scope = str(payload["navigation_scope"])
                postcondition = str(payload["postcondition"])
                source_origin = str(payload["source_origin"])
                source_page_type = str(payload["source_page_type"])
                source_url = str(payload["source_url"])
                target_origin = str(payload["target_origin"])
                target_url = str(payload["target_url"])
                source_url_origin = _origin(source_url)
                target_url_origin = _origin(target_url)
            except (BrowserPolicyError, TypeError, ValueError):
                raise BrowserReconciliationUnprovenError(
                    "Encrypted browser navigation reconciliation intent is invalid"
                ) from None
            expected_verification = BrowserVerification(
                kind=VerificationKind.URL_EQUALS,
                value=target_url,
            )
            if (
                action_kind is not BrowserActionKind.NAVIGATE
                or navigation_scope != "EXACT_URL"
                or postcondition != VerificationKind.URL_EQUALS.value
                or action.kind is not action_kind
                or action.url is None
                or str(action.url) != target_url
                or action.verification != expected_verification
                or action.preconditions
                or action.locator is not None
                or action.coordinates is not None
                or action.value is not None
                or action.file_path is not None
                or action.permission is not BrowserPermission.STANDARD
                or action.confirmation is not ConfirmationState.NOT_REQUIRED
                or action.sensitive_value
                or action_result.verified
                or action_result.error is None
                or attempt.target_code != BrowserActionKind.NAVIGATE.value
                or payload["request_fingerprint"] != effect.operation.request_fingerprint
                or not source_page_type
                or len(source_page_type) > 100
                or source_url_origin != source_origin
                or target_url_origin != target_origin
                or source_url == target_url
                or len(source_url) > 2_000
                or len(target_url) > 500
            ):
                raise BrowserReconciliationUnprovenError(
                    "Uncertain browser action is outside the exact URL navigation contract"
                )
            try:
                observation = BrowserObservation.model_validate(
                    self._worker.call("observe", {"session_id": session_id}, timeout_seconds=75)
                )
                self._validate_live_observation(session, observation)
            except (TypeError, ValueError, BrowserPolicyError):
                raise BrowserReconciliationUnprovenError(
                    "Current page does not prove the exact reviewed navigation target"
                ) from None
            if (
                observation.origin != target_origin
                or observation.url != target_url
                or observation.page_fingerprint == intent.source_page_fingerprint
                or observation.previous_action != BrowserActionKind.NAVIGATE.value
                or not observation.page_type
                or len(observation.page_type) > 100
            ):
                raise BrowserReconciliationUnprovenError(
                    "Current page does not prove the exact reviewed navigation target"
                )
            exact_evidence: dict[str, object] = {
                "policy_version": (ExternalEffectService.NAVIGATION_RECONCILIATION_POLICY_VERSION),
                "operation_id": effect.operation.id,
                "attempt_id": attempt.id,
                "session_id": session_id,
                "action_kind": action_kind.value,
                "navigation_scope": navigation_scope,
                "postcondition": postcondition,
                "request_fingerprint": effect.operation.request_fingerprint,
                "source_page_fingerprint": intent.source_page_fingerprint,
                "source_page_type": source_page_type,
                "source_origin": source_origin,
                "source_url": source_url,
                "result_page_fingerprint": observation.page_fingerprint,
                "result_page_type": observation.page_type,
                "target_origin": target_origin,
                "target_url": target_url,
            }
            review_fingerprint = self._external_effects.request_fingerprint(exact_evidence)
            return (
                BrowserNavigationReconciliationPreview(
                    operation_id=effect.operation.id,
                    attempt_id=attempt.id,
                    session_id=session_id,
                    navigation_scope="EXACT_URL",
                    source_page_type=source_page_type,
                    result_page_type=observation.page_type,
                    result_page_fingerprint=observation.page_fingerprint,
                    review_fingerprint=review_fingerprint,
                    notice=(
                        "The exact reviewed URL target is currently observed after one direct "
                        "navigation. Approval records reconciliation without navigating again."
                    ),
                ),
                observation,
                exact_evidence,
            )
        if set(payload) != {
            "action_kind",
            "control_key",
            "locator",
            "request_fingerprint",
            "source_form_review_fingerprint",
            "source_origin",
            "source_page_type",
            "source_stage",
        }:
            raise BrowserReconciliationUnprovenError(
                "Encrypted browser navigation reconciliation intent is invalid"
            )
        try:
            action_kind = BrowserActionKind(str(payload["action_kind"]))
            locator_value = payload["locator"]
            if not isinstance(locator_value, dict):
                raise ValueError
            locator = SemanticLocator.model_validate(locator_value)
            source_stage = GreenhouseFormStage(str(payload["source_stage"]))
            source_page_type = str(payload["source_page_type"])
            source_origin = str(payload["source_origin"])
            source_form_review = str(payload["source_form_review_fingerprint"])
            control_key = str(payload["control_key"])
        except (TypeError, ValueError):
            raise BrowserReconciliationUnprovenError(
                "Encrypted browser navigation reconciliation intent is invalid"
            ) from None
        expected_precondition = BrowserVerification(
            kind=VerificationKind.LOCATOR_VISIBLE,
            locator=locator,
        )
        if (
            action_kind is not BrowserActionKind.CLICK
            or action.kind is not action_kind
            or action.locator != locator
            or action.preconditions != [expected_precondition]
            or action.intended_result != _GREENHOUSE_NAVIGATION_INTENT
            or action.verification.kind is not VerificationKind.NONE
            or action.permission is not BrowserPermission.ELEVATED
            or action.confirmation is not ConfirmationState.CONFIRMED
            or action.sensitive_value
            or action.value is not None
            or action.file_path is not None
            or action.url is not None
            or action.coordinates is not None
            or action_result.verified
            or action_result.error is None
            or attempt.target_code != BrowserActionKind.CLICK.value
            or payload["request_fingerprint"] != effect.operation.request_fingerprint
            or not source_page_type
            or len(source_page_type) > 100
            or _GREENHOUSE_PAGE_STAGES.get(source_page_type) is not source_stage
            or len(source_form_review) != 64
            or any(value not in "0123456789abcdef" for value in source_form_review)
            or not control_key
            or len(control_key) > 200
        ):
            raise BrowserReconciliationUnprovenError(
                "Uncertain browser action is outside the reviewed navigation contract"
            )
        try:
            observation = BrowserObservation.model_validate(
                self._worker.call("observe", {"session_id": session_id}, timeout_seconds=75)
            )
            self._validate_live_observation(session, observation)
            assessment = GreenhouseFormContractService().assess(observation)
        except (TypeError, ValueError, BrowserPolicyError, GreenhouseFormContractError):
            raise BrowserReconciliationUnprovenError(
                "Current page does not prove a recognized reviewed navigation result"
            ) from None
        if (
            observation.origin != source_origin
            or observation.page_fingerprint == intent.source_page_fingerprint
            or assessment.page_type != observation.page_type
            or assessment.stage is GreenhouseFormStage.CONFIRMATION
            or _GREENHOUSE_STAGE_ORDER[assessment.stage] <= _GREENHOUSE_STAGE_ORDER[source_stage]
        ):
            raise BrowserReconciliationUnprovenError(
                "Current page does not prove a recognized later Greenhouse form stage"
            )
        evidence: dict[str, object] = {
            "policy_version": (ExternalEffectService.NAVIGATION_RECONCILIATION_POLICY_VERSION),
            "operation_id": effect.operation.id,
            "attempt_id": attempt.id,
            "session_id": session_id,
            "action_kind": action_kind.value,
            "control_key": control_key,
            "request_fingerprint": effect.operation.request_fingerprint,
            "source_page_fingerprint": intent.source_page_fingerprint,
            "source_page_type": source_page_type,
            "source_stage": source_stage.value,
            "result_page_fingerprint": observation.page_fingerprint,
            "result_page_type": observation.page_type,
            "result_stage": assessment.stage.value,
            "origin": observation.origin,
        }
        review_fingerprint = self._external_effects.request_fingerprint(evidence)
        return (
            BrowserNavigationReconciliationPreview(
                operation_id=effect.operation.id,
                attempt_id=attempt.id,
                session_id=session_id,
                navigation_scope="GREENHOUSE_STAGE",
                source_page_type=source_page_type,
                result_page_type=observation.page_type,
                result_page_fingerprint=observation.page_fingerprint,
                review_fingerprint=review_fingerprint,
                notice=(
                    "A recognized later Greenhouse form stage is currently observed. "
                    "Approval records reconciliation without repeating the navigation."
                ),
            ),
            observation,
            evidence,
        )

    def _upload_reconciliation_intent(
        self,
        record: BrowserSessionRecord,
        action: BrowserAction,
        observation: BrowserObservation | None,
    ) -> dict[str, object] | None:
        if action.intended_result != _GREENHOUSE_UPLOAD_INTENT:
            return None
        if observation is None:
            raise BrowserPolicyError(
                "Reviewed Greenhouse upload requires a current browser observation"
            )
        if action.file_path is None:
            raise BrowserPolicyError(
                "Reviewed Greenhouse upload requires an approved staged document"
            )
        try:
            assessment = GreenhouseFormContractService().assess(observation)
            source_upload_names = self._bounded_upload_names(observation.upload_status)
        except (ValueError, GreenhouseFormContractError):
            raise BrowserPolicyError(
                "Reviewed Greenhouse upload requires a current recognized form stage"
            ) from None
        upload_path = Path(action.file_path).resolve()
        upload_root = (Path(record.artifact_dir) / "staged-uploads").resolve()
        file_name = upload_path.name
        expected_precondition = (
            BrowserVerification(
                kind=VerificationKind.LOCATOR_VISIBLE,
                locator=action.locator,
            )
            if action.locator is not None
            else None
        )
        controls = [
            item
            for item in assessment.controls
            if item.action is GreenhouseFormAction.REVIEW_DOCUMENT_UPLOAD
            and item.control_kind is BrowserControlKind.FILE_UPLOAD
            and item.control_key
            in {
                observed.control_key
                for observed in observation.controls
                if observed.locator == action.locator
            }
        ]
        observed = [
            item
            for item in observation.controls
            if item.locator == action.locator and item.kind is BrowserControlKind.FILE_UPLOAD
        ]
        if (
            action.kind is not BrowserActionKind.UPLOAD
            or action.locator is None
            or expected_precondition is None
            or action.preconditions != [expected_precondition]
            or action.verification.kind is not VerificationKind.NONE
            or action.permission is not BrowserPermission.ELEVATED
            or action.confirmation is not ConfirmationState.CONFIRMED
            or not action.sensitive_value
            or action.value is not None
            or action.url is not None
            or action.coordinates is not None
            or assessment.stage is GreenhouseFormStage.CONFIRMATION
            or len(controls) != 1
            or len(observed) != 1
            or controls[0].control_key != observed[0].control_key
            or upload_path.parent != upload_root
            or not upload_path.is_file()
            or not file_name
            or len(file_name) > 255
            or Path(file_name).suffix.casefold() not in _GREENHOUSE_DOCUMENT_SUFFIXES
            or file_name in source_upload_names
        ):
            raise BrowserPolicyError(
                "Reviewed Greenhouse upload is outside the reconciliation contract"
            )
        with upload_path.open("rb") as source:
            file_sha256 = hashlib.file_digest(source, "sha256").hexdigest()
        return {
            "action_kind": action.kind.value,
            "control_key": controls[0].control_key,
            "expected_file_bytes": upload_path.stat().st_size,
            "expected_file_name": file_name,
            "expected_file_sha256": file_sha256,
            "locator": action.locator.model_dump(mode="json"),
            "source_form_review_fingerprint": assessment.review_fingerprint,
            "source_origin": observation.origin,
            "source_page_type": observation.page_type,
            "source_stage": assessment.stage.value,
            "source_upload_status_fingerprint": self._external_effects.request_fingerprint(
                source_upload_names
            ),
        }

    def _submission_reconciliation_intent(
        self,
        action: BrowserAction,
        observation: BrowserObservation | None,
    ) -> dict[str, object] | None:
        if action.intended_result != _GREENHOUSE_SUBMISSION_INTENT:
            return None
        if observation is None:
            return None
        host = (urlsplit(observation.url).hostname or "").casefold()
        if host != "greenhouse.io" and not host.endswith(".greenhouse.io"):
            return None
        try:
            assessment = GreenhouseFormContractService().assess(observation)
        except GreenhouseFormContractError:
            raise BrowserPolicyError(
                "Reviewed Greenhouse submission requires a current recognized review stage"
            ) from None
        expected_precondition = (
            BrowserVerification(
                kind=VerificationKind.LOCATOR_VISIBLE,
                locator=action.locator,
            )
            if action.locator is not None
            else None
        )
        contracts = [
            item
            for item in assessment.controls
            if item.action is GreenhouseFormAction.FINAL_SUBMISSION_GATE
            and item.control_kind is BrowserControlKind.BUTTON
        ]
        observed = [
            item
            for item in observation.controls
            if item.locator == action.locator and item.kind is BrowserControlKind.BUTTON
        ]
        if (
            action.kind is not BrowserActionKind.CLICK
            or action.locator is None
            or expected_precondition is None
            or action.preconditions != [expected_precondition]
            or action.verification.kind is not VerificationKind.NONE
            or action.permission is not BrowserPermission.ELEVATED
            or action.confirmation is not ConfirmationState.CONFIRMED
            or action.sensitive_value
            or action.value is not None
            or action.file_path is not None
            or action.url is not None
            or action.coordinates is not None
            or assessment.page_type != observation.page_type
            or observation.page_type != "SUBMISSION_REVIEW"
            or assessment.stage is not GreenhouseFormStage.REVIEW
            or len(contracts) != 1
            or len(observed) != 1
            or contracts[0].control_key != observed[0].control_key
        ):
            raise BrowserPolicyError(
                "Reviewed Greenhouse submission is outside the reconciliation contract"
            )
        definition = PortalCatalog().get(PortalKind.GREENHOUSE)
        return {
            "action_kind": action.kind.value,
            "control_key": contracts[0].control_key,
            "locator": action.locator.model_dump(mode="json"),
            "portal": PortalKind.GREENHOUSE.value,
            "portal_adapter_version": definition.adapter_version,
            "postcondition": "IDENTIFIER_BACKED_CONFIRMATION",
            "source_form_review_fingerprint": assessment.review_fingerprint,
            "source_origin": observation.origin,
            "source_page_type": observation.page_type,
            "source_stage": assessment.stage.value,
        }

    @staticmethod
    def _bounded_upload_names(values: list[str]) -> list[str]:
        if len(values) > 20:
            raise ValueError("Upload observation contains too many filenames")
        names: list[str] = []
        for value in values:
            name = Path(value.replace("\\", "/")).name
            if not name or len(name) > 255 or any(ord(character) < 32 for character in name):
                raise ValueError("Upload observation contains an invalid filename")
            names.append(name)
        return names

    @staticmethod
    def _navigation_reconciliation_intent(
        action: BrowserAction, observation: BrowserObservation | None
    ) -> dict[str, object] | None:
        if action.intended_result != _GREENHOUSE_NAVIGATION_INTENT:
            return BrowserRuntimeService._exact_url_navigation_reconciliation_intent(
                action, observation
            )
        if observation is None:
            raise BrowserPolicyError(
                "Reviewed Greenhouse navigation requires a current browser observation"
            )
        try:
            assessment = GreenhouseFormContractService().assess(observation)
        except GreenhouseFormContractError:
            raise BrowserPolicyError(
                "Reviewed Greenhouse navigation requires a current recognized form stage"
            ) from None
        expected_precondition = (
            BrowserVerification(
                kind=VerificationKind.LOCATOR_VISIBLE,
                locator=action.locator,
            )
            if action.locator is not None
            else None
        )
        controls = [
            item
            for item in assessment.controls
            if item.control_key == assessment.navigation_control_key
            and item.action is GreenhouseFormAction.REVIEW_NAVIGATION
        ]
        observed = [
            item
            for item in observation.controls
            if item.control_key == assessment.navigation_control_key
            and item.locator == action.locator
        ]
        if (
            action.kind is not BrowserActionKind.CLICK
            or action.locator is None
            or expected_precondition is None
            or action.preconditions != [expected_precondition]
            or action.verification.kind is not VerificationKind.NONE
            or action.permission is not BrowserPermission.ELEVATED
            or action.confirmation is not ConfirmationState.CONFIRMED
            or action.sensitive_value
            or action.value is not None
            or action.file_path is not None
            or action.url is not None
            or action.coordinates is not None
            or not assessment.ready_to_advance
            or len(controls) != 1
            or len(observed) != 1
            or assessment.navigation_control_key is None
        ):
            raise BrowserPolicyError(
                "Reviewed Greenhouse navigation is outside the reconciliation contract"
            )
        return {
            "action_kind": action.kind.value,
            "control_key": assessment.navigation_control_key,
            "locator": action.locator.model_dump(mode="json"),
            "source_form_review_fingerprint": assessment.review_fingerprint,
            "source_origin": observation.origin,
            "source_page_type": observation.page_type,
            "source_stage": assessment.stage.value,
        }

    @staticmethod
    def _exact_url_navigation_reconciliation_intent(
        action: BrowserAction, observation: BrowserObservation | None
    ) -> dict[str, object] | None:
        if (
            action.kind is not BrowserActionKind.NAVIGATE
            or action.verification.kind is not VerificationKind.URL_EQUALS
        ):
            return None
        if observation is None:
            raise BrowserPolicyError("Exact URL navigation requires a current browser observation")
        if action.url is None or action.verification.value is None:
            raise BrowserPolicyError("Exact URL navigation requires one explicit target URL")
        target_url = str(action.url)
        try:
            source_origin = _origin(observation.url)
            target_origin = _origin(target_url)
        except BrowserPolicyError:
            raise BrowserPolicyError(
                "Exact URL navigation requires valid source and target URLs"
            ) from None
        if (
            action.verification.value != target_url
            or action.preconditions
            or action.locator is not None
            or action.coordinates is not None
            or action.value is not None
            or action.file_path is not None
            or action.permission is not BrowserPermission.STANDARD
            or action.confirmation is not ConfirmationState.NOT_REQUIRED
            or action.sensitive_value
            or observation.origin != source_origin
            or not observation.page_type
            or len(observation.page_type) > 100
            or len(observation.url) > 2_000
            or len(target_url) > 500
            or observation.url == target_url
        ):
            raise BrowserPolicyError("Exact URL navigation is outside the reconciliation contract")
        return {
            "action_kind": action.kind.value,
            "navigation_scope": "EXACT_URL",
            "postcondition": VerificationKind.URL_EQUALS.value,
            "source_origin": source_origin,
            "source_page_type": observation.page_type,
            "source_url": observation.url,
            "target_origin": target_origin,
            "target_url": target_url,
        }

    def _prove_field_reconciliation(
        self, session_id: str, operation_id: str
    ) -> tuple[
        BrowserFieldReconciliationPreview,
        BrowserObservation,
        dict[str, object],
    ]:
        session = self._record(session_id)
        if session.state is not BrowserSessionState.USER_TAKEOVER:
            raise BrowserSessionStateError("Browser field reconciliation requires user takeover")
        effect = self._external_effects.get(operation_id)
        if (
            effect is None
            or effect.operation.kind is not ExternalEffectKind.BROWSER_ACTION
            or effect.operation.subject_type != "browser_session"
            or effect.operation.subject_id != session_id
            or effect.operation.status is not ExternalEffectStatus.UNCERTAIN
            or effect.reconciliation is None
            or effect.reconciliation.status is not ExternalEffectReconciliationStatus.AVAILABLE
            or len(effect.attempts) != 1
        ):
            raise BrowserReconciliationUnprovenError(
                "External effect is not an available uncertain browser field"
            )
        attempt = effect.attempts[0]
        intent = effect.reconciliation
        if (
            attempt.id != intent.attempt_id
            or attempt.status is not ExternalEffectStatus.UNCERTAIN
            or attempt.provider != "playwright"
        ):
            raise BrowserReconciliationUnprovenError(
                "Uncertain browser field attempt does not match its durable intent"
            )
        actions = [
            item for item in self._repository.list_actions(session_id) if item.id == attempt.id
        ]
        if len(actions) != 1:
            raise BrowserReconciliationUnprovenError(
                "Uncertain browser field has no unique local action evidence"
            )
        action_result = actions[0]
        action = action_result.action
        try:
            payload = self._external_effects.browser_field_reconciliation_payload(intent)
        except ValueError:
            raise BrowserReconciliationUnprovenError(
                "Encrypted browser reconciliation intent is invalid"
            ) from None
        if set(payload) != {"action_kind", "verification", "request_fingerprint"}:
            raise BrowserReconciliationUnprovenError(
                "Encrypted browser reconciliation intent is invalid"
            )
        try:
            action_kind = BrowserActionKind(str(payload["action_kind"]))
            verification_value = payload["verification"]
            if not isinstance(verification_value, dict):
                raise ValueError
            verification = BrowserVerification.model_validate(verification_value)
        except (TypeError, ValueError):
            raise BrowserReconciliationUnprovenError(
                "Encrypted browser reconciliation intent is invalid"
            ) from None
        if (
            action_kind not in _RECONCILABLE_FIELD_ACTIONS
            or verification.kind not in _RECONCILABLE_FIELD_VERIFICATIONS
            or verification.locator is None
            or action.kind is not action_kind
            or action.locator != verification.locator
            or action.intended_result != _FIELD_ACTION_INTENT
            or action.permission is not BrowserPermission.ELEVATED
            or action.confirmation is not ConfirmationState.CONFIRMED
            or not action.sensitive_value
            or action_result.verified
            or action_result.error is None
            or attempt.target_code != action_kind.value
            or payload["request_fingerprint"] != effect.operation.request_fingerprint
            or intent.source_page_fingerprint != action_result.observation.page_fingerprint
        ):
            raise BrowserReconciliationUnprovenError(
                "Uncertain browser action is outside the reviewed field contract"
            )
        result = self._worker.call(
            "verify_postcondition",
            {
                "session_id": session_id,
                "verification": verification.model_dump(mode="json"),
            },
            timeout_seconds=75,
        )
        if set(result) != {"verified", "observation", "error_code"}:
            raise BrowserReconciliationUnprovenError(
                "Browser reconciliation worker response is invalid"
            )
        try:
            observation = BrowserObservation.model_validate(result["observation"])
            self._validate_live_observation(session, observation)
        except (TypeError, ValueError, BrowserPolicyError):
            raise BrowserReconciliationUnprovenError(
                "Browser reconciliation observation is invalid"
            ) from None
        if (
            result["verified"] is not True
            or result["error_code"] is not None
            or observation.page_fingerprint != intent.source_page_fingerprint
            or observation.origin != action_result.observation.origin
            or observation.page_type != action_result.observation.page_type
        ):
            raise BrowserReconciliationUnprovenError(
                "Current page does not prove the exact reviewed field postcondition"
            )
        evidence: dict[str, object] = {
            "policy_version": ExternalEffectService.RECONCILIATION_POLICY_VERSION,
            "operation_id": effect.operation.id,
            "attempt_id": attempt.id,
            "session_id": session_id,
            "action_kind": action_kind.value,
            "verification_kind": verification.kind.value,
            "request_fingerprint": effect.operation.request_fingerprint,
            "source_page_fingerprint": intent.source_page_fingerprint,
            "result_page_fingerprint": observation.page_fingerprint,
            "origin": observation.origin,
            "page_type": observation.page_type,
        }
        review_fingerprint = self._external_effects.request_fingerprint(evidence)
        return (
            BrowserFieldReconciliationPreview(
                operation_id=effect.operation.id,
                attempt_id=attempt.id,
                session_id=session_id,
                action_kind=action_kind,
                verification_kind=verification.kind,
                page_fingerprint=observation.page_fingerprint,
                review_fingerprint=review_fingerprint,
                notice=(
                    "The exact encrypted field postcondition is currently observed. "
                    "Approval records reconciliation without repeating the browser action."
                ),
            ),
            observation,
            evidence,
        )

    @staticmethod
    def _is_reconcilable_field_action(action: BrowserAction) -> bool:
        return (
            action.kind in _RECONCILABLE_FIELD_ACTIONS
            and action.verification.kind in _RECONCILABLE_FIELD_VERIFICATIONS
            and action.locator is not None
            and action.verification.locator == action.locator
            and action.intended_result == _FIELD_ACTION_INTENT
            and action.permission is BrowserPermission.ELEVATED
            and action.confirmation is ConfirmationState.CONFIRMED
            and action.sensitive_value
        )

    def _active_record(
        self, session_id: str, *, allow_takeover: bool = False
    ) -> BrowserSessionRecord:
        record = self._record(session_id)
        valid_states = {BrowserSessionState.ACTIVE}
        if allow_takeover:
            valid_states.add(BrowserSessionState.USER_TAKEOVER)
        if record.state not in valid_states:
            raise BrowserSessionStateError(
                f"Browser session {session_id} is {record.state}, not active"
            )
        return record

    def _ensure_no_unresolved_effect(self, session_id: str) -> None:
        if self._external_effects.has_unresolved_subject("browser_session", session_id):
            self._repository.set_state(session_id, BrowserSessionState.USER_TAKEOVER)
            raise BrowserSessionStateError(
                "Browser session has an unresolved external action; reconcile it before resuming"
            )

    def _raise_uncertain_action(
        self,
        record: BrowserSessionRecord,
        action: BrowserAction,
        *,
        sequence: int,
        operation_id: str,
        attempt_id: str,
        observation: BrowserObservation | None,
        error_code: str,
        cause: Exception | None = None,
        persist_action: bool = True,
    ) -> Never:
        trusted_observation = observation or record.observation
        if trusted_observation is None:
            error_code = "LOCAL_EVIDENCE_UNAVAILABLE"
        elif persist_action:
            uncertain_result = BrowserActionResult(
                id=attempt_id,
                session_id=record.id,
                sequence=sequence,
                action=action,
                verified=False,
                attempts=1,
                observation=trusted_observation,
                error=error_code,
                created_at=datetime.now(UTC),
            )
            try:
                self._repository.add_action(uncertain_result)
                updated = self._record(record.id)
                self._save_checkpoint(updated, trusted_observation, pending_action=action)
            except Exception:
                error_code = "LOCAL_EVIDENCE_PERSIST_FAILED"
        try:
            self._repository.set_state(record.id, BrowserSessionState.USER_TAKEOVER)
        finally:
            self._external_effects.finish(
                operation_id,
                attempt_id,
                status=ExternalEffectStatus.UNCERTAIN,
                error_code=error_code,
            )
        raise BrowserActionUncertainError(
            "Browser action outcome is uncertain; automatic retry is blocked pending reconciliation"
        ) from cause

    def _validate_action(
        self,
        record: BrowserSessionRecord,
        action: BrowserAction,
        *,
        operation_scope: WorkerOperationScope | None = None,
    ) -> None:
        if (
            action.verification.kind
            in {VerificationKind.APPLICATION_SUBMITTED, VerificationKind.APPLICATION_STARTED}
            and operation_scope is None
        ):
            raise BrowserPolicyError("Separate exact native operation authority is required")
        if (
            action.kind not in {BrowserActionKind.WAIT_FOR, BrowserActionKind.SCREENSHOT}
            and self._employer_handoffs is not None
        ):
            allowed_receipt_id = (
                operation_scope.authority.operation_id
                if operation_scope is not None
                and operation_scope.authority.purpose == "FINAL_SUBMISSION"
                else None
            )
            try:
                self._employer_handoffs.require_runtime_mutation(
                    record.workflow_id, allowed_receipt_id=allowed_receipt_id
                )
            except EmployerHandoffConflictError as error:
                raise BrowserPolicyError(str(error)) from None
        private_observation = bool(record.observation and record.observation.private_context)
        guarded = bool(
            self._employer_handoffs and self._employer_handoffs.is_private_session(record.id)
        )
        if operation_scope is not None:
            # Storage is mandatory even in local fixture mode. A missing dependency
            # must never convert a private/admitted context into a direct-board session.
            repository = self._employer_handoffs
            if repository is None:
                raise BrowserPolicyError("Operation authority storage is unavailable")
            scope = operation_scope.authority
            repository.require_operation_context(
                scope.application_id,
                scope.run_id,
                record.id,
                record.workflow_id,
                record.allowed_origins,
            )
            if guarded or private_observation:
                if not guarded or not private_observation or scope.employer_binding_id is None:
                    raise BrowserPolicyError("Exact active destination binding is required")
                binding = repository.binding(scope.employer_binding_id)
                observed = record.observation
                assert observed is not None and observed.private_context is not None
                private = observed.private_context
                if (
                    binding.status != "ACTIVE"
                    or binding.revision != scope.employer_binding_revision
                    or binding.browser_session_id != record.id
                    or binding.run_id != scope.run_id
                    or binding.context.application_id != scope.application_id
                    or binding.context.workflow_id != record.workflow_id
                    or binding.destination_origin != observed.origin
                    or record.allowed_origins != [binding.destination_origin]
                    or binding.browser_context_id != private.browser_context_id
                    or binding.account_context_fingerprint != private.account_context_fingerprint
                    or binding.destination_target_fingerprint != private.target_fingerprint
                    or binding.destination_url_fingerprint != private.current_url_fingerprint
                ):
                    raise BrowserPolicyError("Exact active destination authority changed")
            elif scope.employer_binding_id is not None:
                raise BrowserPolicyError("Employer binding cannot authorize a direct session")
        elif private_observation and action.kind not in {
            BrowserActionKind.WAIT_FOR,
            BrowserActionKind.SCREENSHOT,
        }:
            raise BrowserPolicyError("Reviewed destination binding execution is required")
        if (
            action.kind not in {BrowserActionKind.WAIT_FOR, BrowserActionKind.SCREENSHOT}
            and self._employer_handoffs is not None
        ):
            if guarded and operation_scope is None:
                raise BrowserPolicyError("Reviewed destination binding execution is required")
            try:
                if not guarded:
                    self._employer_handoffs.require_direct_scope(
                        record.workflow_id, record.allowed_origins
                    )
            except EmployerHandoffConflictError as error:
                raise BrowserPolicyError(str(error)) from None
        if action.confirmation is ConfirmationState.REQUIRED:
            raise BrowserPolicyError("Browser action still requires user confirmation")
        if (
            action.permission is BrowserPermission.ELEVATED
            and action.confirmation is not ConfirmationState.CONFIRMED
        ):
            raise BrowserPolicyError("Elevated browser actions require confirmed user approval")
        if action.kind is BrowserActionKind.NAVIGATE and (
            action.url is None or _origin(str(action.url)) not in record.allowed_origins
        ):
            raise BrowserPolicyError("Navigation target is outside the session allowlist")
        if action.kind is BrowserActionKind.UPLOAD:
            if action.file_path is None:
                raise BrowserPolicyError("Upload action requires an approved file path")
            upload_path = Path(action.file_path).resolve()
            approved_root = self._browser_data_dir.parent
            if not upload_path.is_file() or not upload_path.is_relative_to(approved_root):
                raise BrowserPolicyError("Upload path is outside the approved runtime directory")

    @staticmethod
    def _validate_observation(
        record: BrowserSessionRecord, observation: BrowserObservation
    ) -> None:
        if observation.origin not in record.allowed_origins:
            raise BrowserPolicyError("Browser observation escaped the session origin allowlist")

    def _validate_live_observation(
        self, record: BrowserSessionRecord, observation: BrowserObservation
    ) -> None:
        try:
            self._validate_observation(record, observation)
        except BrowserPolicyError:
            self._repository.set_state(record.id, BrowserSessionState.USER_TAKEOVER)
            raise

    def _save_checkpoint(
        self,
        record: BrowserSessionRecord,
        observation: BrowserObservation,
        *,
        pending_action: BrowserAction | None,
    ) -> None:
        if is_search_workflow(record.workflow_id) or is_provider_setup(record.workflow_id):
            # Search has independent encrypted admission/capture provenance, not
            # application workflow state or application recovery checkpoints.
            return
        workflow = self._workbench.get_snapshot(record.workflow_id)
        if workflow is None:
            raise LookupError(f"Workflow {record.workflow_id} was not found")
        sequence = self._checkpoints.next_sequence(record.workflow_id)
        payload: dict[str, object] = {
            "browser_session_id": record.id,
            "portal_origin": observation.origin,
            "page_type": observation.page_type,
            "url": observation.url,
            "browser_storage_reference": record.user_data_dir,
            "screenshot_path": observation.screenshot_path,
            "trace_path": record.trace_path,
            "pending_action": (
                pending_action.model_dump(mode="json") if pending_action is not None else None
            ),
            "retry_count": 0,
        }
        checkpoint = EncryptedCheckpointRecord(
            id=str(uuid4()),
            workflow_id=record.workflow_id,
            sequence=sequence,
            state=workflow.state,
            page_fingerprint=observation.page_fingerprint,
            encrypted_payload=self._cipher.encrypt_json(
                payload, context=f"checkpoint:{record.workflow_id}:{sequence}"
            ),
            created_at=utc_now(),
        )
        self._checkpoints.add_encrypted(checkpoint)
