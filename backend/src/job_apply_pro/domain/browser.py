import hashlib
import json
import re
from datetime import datetime
from enum import StrEnum
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, model_validator

_UUID_PATTERN = r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"


class BrowserEngine(StrEnum):
    CHROMIUM = "chromium"
    CHROME = "chrome"
    EDGE = "msedge"


class BrowserSessionState(StrEnum):
    STARTING = "STARTING"
    ACTIVE = "ACTIVE"
    USER_TAKEOVER = "USER_TAKEOVER"
    STOPPED = "STOPPED"
    FAILED = "FAILED"


class BrowserProfileState(StrEnum):
    AVAILABLE = "AVAILABLE"
    ACTIVE = "ACTIVE"
    CLEANUP_PENDING = "CLEANUP_PENDING"
    RETIRED = "RETIRED"
    INCONSISTENT = "INCONSISTENT"


class LocatorStrategy(StrEnum):
    ROLE = "ROLE"
    LABEL = "LABEL"
    TEXT = "TEXT"
    TEST_ID = "TEST_ID"
    CSS = "CSS"
    XPATH = "XPATH"
    ACCESSIBILITY = "ACCESSIBILITY"
    COORDINATE = "COORDINATE"


class BrowserActionKind(StrEnum):
    NAVIGATE = "NAVIGATE"
    CLICK = "CLICK"
    FILL = "FILL"
    SELECT = "SELECT"
    SELECT_LABEL = "SELECT_LABEL"
    CHOOSE_CONTROLLED_OPTION = "CHOOSE_CONTROLLED_OPTION"
    CHECK = "CHECK"
    UNCHECK = "UNCHECK"
    UPLOAD = "UPLOAD"
    WAIT_FOR = "WAIT_FOR"
    SCREENSHOT = "SCREENSHOT"


class BrowserActionDisposition(StrEnum):
    """Worker proof about whether one admitted browser mutation took effect."""

    NOT_APPLIED = "NOT_APPLIED"
    CONFIRMED = "CONFIRMED"
    UNCERTAIN = "UNCERTAIN"


class BrowserControlKind(StrEnum):
    TEXT = "TEXT"
    TEXT_AREA = "TEXT_AREA"
    EMAIL = "EMAIL"
    TELEPHONE = "TELEPHONE"
    NUMBER = "NUMBER"
    DATE = "DATE"
    SELECT = "SELECT"
    RADIO_GROUP = "RADIO_GROUP"
    CHECKBOX = "CHECKBOX"
    FILE_UPLOAD = "FILE_UPLOAD"
    SIGNATURE = "SIGNATURE"
    DISCLOSURE = "DISCLOSURE"
    BUTTON = "BUTTON"
    LINK = "LINK"
    CUSTOM = "CUSTOM"


class BrowserPermission(StrEnum):
    READ = "READ"
    STANDARD = "STANDARD"
    ELEVATED = "ELEVATED"


class ConfirmationState(StrEnum):
    NOT_REQUIRED = "NOT_REQUIRED"
    REQUIRED = "REQUIRED"
    CONFIRMED = "CONFIRMED"


class VerificationKind(StrEnum):
    NONE = "NONE"
    URL_CONTAINS = "URL_CONTAINS"
    URL_EQUALS = "URL_EQUALS"
    TITLE_CONTAINS = "TITLE_CONTAINS"
    TEXT_VISIBLE = "TEXT_VISIBLE"
    LOCATOR_VISIBLE = "LOCATOR_VISIBLE"
    VALUE_EQUALS = "VALUE_EQUALS"
    SELECTED_LABEL_EQUALS = "SELECTED_LABEL_EQUALS"
    CHECKED_EQUALS = "CHECKED_EQUALS"
    FILE_INPUT_SHA256 = "FILE_INPUT_SHA256"
    APPLICATION_STAGE_ADVANCED = "APPLICATION_STAGE_ADVANCED"
    APPLICATION_STARTED = "APPLICATION_STARTED"
    APPLICATION_SUBMITTED = "APPLICATION_SUBMITTED"


class SemanticLocator(BaseModel):
    model_config = ConfigDict(frozen=True)

    strategy: LocatorStrategy
    value: str = Field(min_length=1, max_length=500)
    name: str | None = Field(default=None, max_length=300)
    exact: bool = True


class BrowserCoordinates(BaseModel):
    model_config = ConfigDict(frozen=True)

    x: float = Field(ge=0)
    y: float = Field(ge=0)


class BrowserVerification(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: VerificationKind = VerificationKind.NONE
    value: str | None = Field(default=None, max_length=2000)
    locator: SemanticLocator | None = None


class BrowserRetryPolicy(BaseModel):
    model_config = ConfigDict(frozen=True)

    max_attempts: Literal[1] = 1
    backoff_ms: Literal[0] = 0
    allow_after_worker_restart: Literal[False] = False


class BrowserAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: BrowserActionKind
    locator: SemanticLocator | None = None
    coordinates: BrowserCoordinates | None = None
    url: AnyHttpUrl | None = None
    value: str | None = Field(default=None, max_length=10_000)
    file_path: str | None = Field(default=None, max_length=2_000)
    preconditions: list[BrowserVerification] = Field(default_factory=list, max_length=101)
    intended_result: str = Field(min_length=1, max_length=500)
    timeout_ms: int = Field(default=10_000, ge=250, le=60_000)
    verification: BrowserVerification = Field(default_factory=BrowserVerification)
    retry: BrowserRetryPolicy = Field(default_factory=BrowserRetryPolicy)
    permission: BrowserPermission = BrowserPermission.STANDARD
    confirmation: ConfirmationState = ConfirmationState.NOT_REQUIRED
    sensitive_value: bool = False


class BrowserTab(BaseModel):
    model_config = ConfigDict(frozen=True)

    index: int = Field(ge=0)
    url: str
    title: str
    active: bool


class BrowserHeading(BaseModel):
    """One bounded visible heading used for provider-specific read-only review."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    level: Literal[1, 2, 3]
    text: str = Field(min_length=1, max_length=300)


class BrowserStructuredJobPosting(BaseModel):
    """Bounded JobPosting JSON-LD observed without executing page actions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    employer: str = Field(min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    description: str = Field(min_length=1, max_length=50_000)
    source_url: str | None = Field(default=None, max_length=2_000)
    identifier: str | None = Field(default=None, max_length=200)


class BrowserControlOption(BaseModel):
    model_config = ConfigDict(frozen=True)

    value: str = Field(max_length=500)
    label: str = Field(max_length=300)
    locator: SemanticLocator | None = None


class BrowserObservedTarget(BaseModel):
    """Opaque worker-local destination; never an origin grant or a raw URL."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reference: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    origin: str = Field(min_length=1, max_length=500)
    display_url: str = Field(min_length=1, max_length=2_000)
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_sequence: int = Field(ge=1)


class BrowserObservedControl(BaseModel):
    """Privacy-bounded, deterministic description of one observed page control."""

    model_config = ConfigDict(frozen=True)

    index: int = Field(ge=0, le=999)
    control_key: str = Field(min_length=1, max_length=200)
    kind: BrowserControlKind
    tag: str = Field(max_length=40)
    input_type: str = Field(default="", max_length=40)
    role: str = Field(default="", max_length=80)
    element_id: str = Field(default="", max_length=300)
    field_name: str = Field(default="", max_length=300)
    group_label: str = Field(default="", max_length=300)
    label: str = Field(default="", max_length=300)
    label_source: str = Field(default="NONE", max_length=40)
    text: str = Field(default="", max_length=200)
    href: str = Field(default="", max_length=2_000)
    resolved_href: str = Field(default="", max_length=2_000)
    href_has_query: bool = False
    href_has_fragment: bool = False
    href_has_credentials: bool = False
    href_download: bool = False
    observed_target: BrowserObservedTarget | None = None
    canonical_field: str = Field(default="", max_length=160)
    section_path: list[str] = Field(default_factory=list, max_length=10)
    repeat_group: str = Field(default="", max_length=200)
    repeat_index: int | None = Field(default=None, ge=0, le=99)
    repeat_count: int = Field(default=1, ge=1, le=100)
    conditional_region: str = Field(default="", max_length=200)
    conditional_trigger: str = Field(default="", max_length=300)
    widget_popup: str = Field(default="", max_length=40)
    widget_expanded: bool | None = None
    widget_multiselectable: bool = False
    widget_searchable: bool = False
    widget_contenteditable: bool = False
    widget_controls_one_visible_listbox: bool = False
    accept: str = Field(default="", max_length=500)
    checked: bool = False
    required: bool = False
    native_required: bool = False
    accessible_required: bool = False
    disabled: bool = False
    native_disabled: bool = False
    inherited_disabled: bool = False
    accessible_disabled: bool = False
    read_only: bool = False
    native_read_only: bool = False
    accessible_read_only: bool = False
    busy: bool = False
    control_busy: bool = False
    form_busy: bool = False
    inert: bool = False
    direct_inert: bool = False
    inherited_inert: bool = False
    accessibility_hidden: bool = False
    direct_accessibility_hidden: bool = False
    inherited_accessibility_hidden: bool = False
    visible: bool = False
    will_validate: bool = False
    constraint_satisfied: bool = False
    accessible_invalid: bool = False
    legal_attestation: bool = False
    character_limit: int | None = Field(default=None, ge=1, le=20_000)
    minimum_number: float | None = None
    maximum_number: float | None = None
    earliest_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    latest_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    options: list[BrowserControlOption] = Field(default_factory=list, max_length=100)
    locator: SemanticLocator | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_worker_control(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        item = dict(value)
        tag = str(item.get("tag", "")).casefold()[:40]
        input_type = str(item.get("input_type", item.get("type", ""))).casefold()[:40]
        role = str(item.get("role", ""))[:80]
        label = str(item.get("label", "")).strip()[:300]
        text = str(item.get("text", "")).strip()[:200]
        field_name = str(item.get("field_name", item.get("fieldName", "")))[:300]
        element_id = str(item.get("element_id", item.get("id", "")))[:300]
        group_label = str(item.get("group_label", item.get("groupLabel", "")))[:300]
        label_source = str(item.get("label_source", item.get("labelSource", "NONE")))[:40]
        canonical_field = str(item.get("canonical_field", item.get("canonicalField", "")))[:160]
        raw_section_path = item.get("section_path", item.get("sectionPath", []))
        section_path = (
            [str(value).strip()[:300] for value in raw_section_path[:10] if str(value).strip()]
            if isinstance(raw_section_path, list)
            else []
        )
        raw_options = item.get("options", [])
        options = []
        if isinstance(raw_options, list):
            for option in raw_options[:100]:
                if isinstance(option, BaseModel):
                    option = option.model_dump(mode="json")
                if isinstance(option, dict):
                    option_value = str(option.get("value", ""))[:500]
                    option_label = str(option.get("label", option_value))[:300]
                    option_locator = option.get("locator")
                else:
                    option_value = option_label = str(option)[:300]
                    option_locator = None
                options.append(
                    {
                        "value": option_value,
                        "label": option_label,
                        "locator": option_locator,
                    }
                )
        if tag == "textarea":
            kind = BrowserControlKind.TEXT_AREA
        elif tag == "select":
            kind = BrowserControlKind.SELECT
        elif role in {"combobox", "listbox"} and tag != "select":
            kind = BrowserControlKind.CUSTOM
        elif tag == "button" or role == "button" or input_type in {"button", "submit"}:
            kind = BrowserControlKind.BUTTON
        elif tag == "a" or role == "link":
            kind = BrowserControlKind.LINK
        elif input_type == "email":
            kind = BrowserControlKind.EMAIL
        elif input_type == "tel":
            kind = BrowserControlKind.TELEPHONE
        elif input_type == "number":
            kind = BrowserControlKind.NUMBER
        elif input_type == "date":
            kind = BrowserControlKind.DATE
        elif input_type == "radio":
            kind = BrowserControlKind.RADIO_GROUP
        elif input_type == "checkbox":
            kind = BrowserControlKind.CHECKBOX
        elif input_type == "file":
            kind = BrowserControlKind.FILE_UPLOAD
        elif tag == "input" and input_type not in {"hidden", "password"}:
            kind = BrowserControlKind.TEXT
        else:
            kind = BrowserControlKind.CUSTOM
        semantic_name = (group_label if input_type == "radio" and group_label else label) or str(
            item.get("name", "")
        ).strip()[:300]
        locator: dict[str, object] | None = None
        role_by_kind = {
            BrowserControlKind.TEXT: "textbox",
            BrowserControlKind.TEXT_AREA: "textbox",
            BrowserControlKind.EMAIL: "textbox",
            BrowserControlKind.TELEPHONE: "textbox",
            BrowserControlKind.NUMBER: "spinbutton",
            BrowserControlKind.DATE: "textbox",
            BrowserControlKind.SELECT: "combobox",
            BrowserControlKind.CHECKBOX: "checkbox",
        }
        semantic_role = role_by_kind.get(kind)
        if kind is BrowserControlKind.CUSTOM and role.casefold() in {
            "combobox",
            "listbox",
        }:
            semantic_role = role.casefold()
        if semantic_name and label_source == "ARIA_LABELLEDBY" and semantic_role:
            locator = {
                "strategy": LocatorStrategy.ROLE,
                "value": semantic_role,
                "name": semantic_name,
                "exact": True,
            }
        elif semantic_name:
            locator = {
                "strategy": LocatorStrategy.LABEL,
                "value": semantic_name,
                "exact": True,
            }
        elif kind in {BrowserControlKind.BUTTON, BrowserControlKind.LINK} and text:
            locator = {
                "strategy": LocatorStrategy.ROLE,
                "value": "button" if kind is BrowserControlKind.BUTTON else "link",
                "name": text,
                "exact": True,
            }
        index = int(item.get("index", 0))
        key_payload = {
            "id": element_id,
            "name": field_name,
            "label": semantic_name,
            "tag": tag,
            "type": input_type,
            "group": group_label,
            "index": 0 if input_type == "radio" and field_name else index,
        }
        control_key = (
            str(item.get("control_key", "")).strip()
            or hashlib.sha256(
                json.dumps(key_payload, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()[:32]
        )
        legal_text = " ".join((label, group_label, text)).casefold()
        legal_attestation = bool(item.get("legal_attestation")) or bool(
            re.search(
                r"\b(?:certif(?:y|ication)|attest|signature|consent|agree|terms)\b",
                legal_text,
            )
        )
        if "signature" in legal_text:
            kind = BrowserControlKind.SIGNATURE
        elif re.search(r"\b(?:disclosure|consent|terms)\b", legal_text):
            kind = BrowserControlKind.DISCLOSURE

        def optional_scalar(*names: str) -> object | None:
            for name in names:
                candidate: object = item.get(name)
                if candidate not in {None, ""}:
                    return candidate
            return None

        href = str(item.get("href", ""))[:2_000]
        resolved_href = str(item.get("resolved_href", item.get("resolvedHref", "")))[:2_000]
        href_has_query = bool(item.get("href_has_query", item.get("hrefHasQuery")))
        href_has_fragment = bool(item.get("href_has_fragment", item.get("hrefHasFragment")))
        href_has_credentials = bool(
            item.get("href_has_credentials", item.get("hrefHasCredentials"))
        )
        href_download = bool(item.get("href_download", item.get("hrefDownload")))
        if href:
            parsed_href = urlsplit(href)
            href_has_query = href_has_query or bool(parsed_href.query)
            href_has_fragment = href_has_fragment or bool(parsed_href.fragment)
            href_has_credentials = href_has_credentials or bool(
                parsed_href.username or parsed_href.password
            )
            href = urlunsplit(
                (
                    parsed_href.scheme,
                    parsed_href.netloc.rsplit("@", 1)[-1],
                    parsed_href.path,
                    "",
                    "",
                )
            )[:2_000]
        if resolved_href:
            parsed_resolved_href = urlsplit(resolved_href)
            href_has_query = href_has_query or bool(parsed_resolved_href.query)
            href_has_fragment = href_has_fragment or bool(parsed_resolved_href.fragment)
            href_has_credentials = href_has_credentials or bool(
                parsed_resolved_href.username or parsed_resolved_href.password
            )
            resolved_href = urlunsplit(
                (
                    parsed_resolved_href.scheme,
                    parsed_resolved_href.netloc.rsplit("@", 1)[-1],
                    parsed_resolved_href.path,
                    "",
                    "",
                )
            )[:2_000]
        native_required = bool(
            item.get("native_required", item.get("nativeRequired", item.get("required")))
        )
        accessible_required = bool(item.get("accessible_required", item.get("accessibleRequired")))
        native_disabled = bool(
            item.get("native_disabled", item.get("nativeDisabled", item.get("disabled")))
        )
        inherited_disabled = bool(item.get("inherited_disabled", item.get("inheritedDisabled")))
        accessible_disabled = bool(item.get("accessible_disabled", item.get("accessibleDisabled")))
        native_read_only = bool(
            item.get("native_read_only", item.get("nativeReadOnly", item.get("read_only")))
        )
        accessible_read_only = bool(
            item.get("accessible_read_only", item.get("accessibleReadOnly"))
        )
        control_busy = bool(item.get("control_busy", item.get("controlBusy")))
        form_busy = bool(item.get("form_busy", item.get("formBusy")))
        direct_inert = bool(item.get("direct_inert", item.get("directInert")))
        inherited_inert = bool(item.get("inherited_inert", item.get("inheritedInert")))
        direct_accessibility_hidden = bool(
            item.get("direct_accessibility_hidden", item.get("directAccessibilityHidden"))
        )
        inherited_accessibility_hidden = bool(
            item.get(
                "inherited_accessibility_hidden",
                item.get("inheritedAccessibilityHidden"),
            )
        )
        return {
            "index": index,
            "control_key": control_key,
            "kind": kind,
            "tag": tag,
            "input_type": input_type,
            "role": role,
            "element_id": element_id,
            "field_name": field_name,
            "group_label": group_label,
            "label": label,
            "label_source": label_source,
            "text": text,
            "href": href,
            "resolved_href": resolved_href,
            "href_has_query": href_has_query,
            "href_has_fragment": href_has_fragment,
            "href_has_credentials": href_has_credentials,
            "href_download": href_download,
            "observed_target": item.get("observed_target"),
            "canonical_field": canonical_field,
            "section_path": section_path,
            "repeat_group": str(item.get("repeat_group", item.get("repeatGroup", "")))[:200],
            "repeat_index": optional_scalar("repeat_index", "repeatIndex"),
            "repeat_count": item.get("repeat_count", item.get("repeatCount", 1)),
            "conditional_region": str(
                item.get("conditional_region", item.get("conditionalRegion", ""))
            )[:200],
            "conditional_trigger": str(
                item.get("conditional_trigger", item.get("conditionalTrigger", ""))
            )[:300],
            "widget_popup": str(item.get("widget_popup", item.get("widgetPopup", "")))[:40],
            "widget_expanded": optional_scalar("widget_expanded", "widgetExpanded"),
            "widget_multiselectable": bool(
                item.get("widget_multiselectable", item.get("widgetMultiselectable"))
            ),
            "widget_searchable": bool(item.get("widget_searchable", item.get("widgetSearchable"))),
            "widget_contenteditable": bool(
                item.get("widget_contenteditable", item.get("widgetContenteditable"))
            ),
            "widget_controls_one_visible_listbox": bool(
                item.get(
                    "widget_controls_one_visible_listbox",
                    item.get("widgetControlsOneVisibleListbox"),
                )
            ),
            "accept": str(item.get("accept", ""))[:500],
            "checked": bool(item.get("checked")),
            "required": bool(item.get("required")) or native_required or accessible_required,
            "native_required": native_required,
            "accessible_required": accessible_required,
            "disabled": bool(item.get("disabled"))
            or native_disabled
            or inherited_disabled
            or accessible_disabled,
            "native_disabled": native_disabled or inherited_disabled,
            "inherited_disabled": inherited_disabled,
            "accessible_disabled": accessible_disabled,
            "read_only": bool(item.get("read_only", item.get("readOnly")))
            or native_read_only
            or accessible_read_only,
            "native_read_only": native_read_only,
            "accessible_read_only": accessible_read_only,
            "busy": bool(item.get("busy")) or control_busy or form_busy,
            "control_busy": control_busy,
            "form_busy": form_busy,
            "inert": bool(item.get("inert")) or direct_inert or inherited_inert,
            "direct_inert": direct_inert,
            "inherited_inert": inherited_inert,
            "accessibility_hidden": bool(
                item.get("accessibility_hidden", item.get("accessibilityHidden"))
            )
            or direct_accessibility_hidden
            or inherited_accessibility_hidden,
            "direct_accessibility_hidden": direct_accessibility_hidden,
            "inherited_accessibility_hidden": inherited_accessibility_hidden,
            "visible": bool(item.get("visible")),
            "will_validate": bool(item.get("will_validate", item.get("willValidate"))),
            "constraint_satisfied": bool(
                item.get("constraint_satisfied", item.get("constraintSatisfied"))
            ),
            "accessible_invalid": bool(
                item.get("accessible_invalid", item.get("accessibleInvalid"))
            ),
            "legal_attestation": legal_attestation,
            "character_limit": optional_scalar("character_limit", "maxLength"),
            "minimum_number": optional_scalar("minimum_number", "min"),
            "maximum_number": optional_scalar("maximum_number", "max"),
            "earliest_date": optional_scalar("earliest_date", "minDate"),
            "latest_date": optional_scalar("latest_date", "maxDate"),
            "options": options,
            "locator": locator,
        }


class BrowserAuthorityContext(BaseModel):
    """Worker-lifetime identity proof; no raw account credentials or target URL."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    browser_context_id: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    account_context_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    current_url_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class BrowserPrivateContext(BrowserAuthorityContext):
    current_url_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    target_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")


class BrowserObservation(BaseModel):
    model_config = ConfigDict(frozen=True)

    authority_context: BrowserAuthorityContext | None = None
    private_context: BrowserPrivateContext | None = None
    sequence: int = Field(ge=1)
    url: str
    title: str
    origin: str
    page_type: str
    page_fingerprint: str
    headings: list[BrowserHeading] = Field(default_factory=list, max_length=50)
    structured_job_postings: list[BrowserStructuredJobPosting] = Field(
        default_factory=list, max_length=100
    )
    structured_job_postings_complete: bool = False
    tabs: list[BrowserTab]
    accessibility_snapshot: str
    visible_text: str
    controls: list[BrowserObservedControl]
    validation_errors: list[str]
    modals: list[str]
    console_errors: list[str]
    network_failures: list[str]
    upload_status: list[str]
    download_status: list[str]
    screenshot_path: str
    trace_path: str | None = None
    previous_action: str | None = None
    observed_at: datetime


class BrowserSessionCreate(BaseModel):
    model_config = ConfigDict(frozen=True)

    workflow_id: str = Field(min_length=1, max_length=100)
    start_url: AnyHttpUrl
    engine: BrowserEngine = BrowserEngine.CHROMIUM
    profile_name: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    headless: bool | None = None
    allowed_origins: list[str] = Field(default_factory=list, max_length=20)


class BrowserSessionSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    workflow_id: str
    engine: BrowserEngine
    profile_name: str
    state: BrowserSessionState
    current_url: str
    allowed_origins: list[str]
    observation: BrowserObservation | None
    action_count: int = Field(ge=0)
    trace_path: str | None = None
    created_at: datetime
    updated_at: datetime


class BrowserSessionRecord(BrowserSessionSnapshot):
    model_config = ConfigDict(frozen=True)

    user_data_dir: str
    artifact_dir: str
    headless: bool


class BrowserProfileSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    engine: BrowserEngine
    profile_name: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    state: BrowserProfileState
    allowed_origins: list[str] = Field(max_length=20)
    session_count: int = Field(ge=1)
    last_used_at: datetime
    pending_cleanup_id: str | None = Field(default=None, pattern=_UUID_PATTERN)


class BrowserProfileRetirementPreview(BrowserProfileSnapshot):
    model_config = ConfigDict(frozen=True)

    file_count: int = Field(ge=0)
    directory_count: int = Field(ge=1)
    total_bytes: int = Field(ge=0)
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    notice: str = Field(min_length=1, max_length=500)


class BrowserProfileRetirementApproval(BaseModel):
    model_config = ConfigDict(frozen=True)

    engine: BrowserEngine
    profile_name: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["RETIRE LOCAL BROWSER PROFILE"]


class BrowserProfileRetirementResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    engine: BrowserEngine
    profile_name: str
    removed: Literal[True]
    retired_at: datetime
    notice: str = Field(min_length=1, max_length=500)


class BrowserProfileCleanupPreview(BrowserProfileSnapshot):
    model_config = ConfigDict(frozen=True)

    cleanup_id: str = Field(pattern=_UUID_PATTERN)
    file_count: int = Field(ge=0)
    directory_count: int = Field(ge=1)
    total_bytes: int = Field(ge=0)
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    notice: str = Field(min_length=1, max_length=500)


class BrowserProfileCleanupApproval(BaseModel):
    model_config = ConfigDict(frozen=True)

    engine: BrowserEngine
    profile_name: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    cleanup_id: str = Field(pattern=_UUID_PATTERN)
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["REMOVE ISOLATED PROFILE DATA"]


class BrowserProfileCleanupResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    engine: BrowserEngine
    profile_name: str
    cleanup_id: str = Field(pattern=_UUID_PATTERN)
    removed: Literal[True]
    cleaned_at: datetime
    notice: str = Field(min_length=1, max_length=500)


class BrowserActionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    session_id: str
    sequence: int = Field(ge=1)
    action: BrowserAction
    verified: bool
    attempts: int = Field(ge=1, le=3)
    observation: BrowserObservation
    error: str | None = None
    created_at: datetime


class BrowserFieldReconciliationPreview(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_id: str = Field(pattern=_UUID_PATTERN)
    attempt_id: str = Field(pattern=_UUID_PATTERN)
    session_id: str = Field(pattern=_UUID_PATTERN)
    action_kind: BrowserActionKind
    verification_kind: VerificationKind
    page_fingerprint: str = Field(min_length=1, max_length=200)
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    notice: str = Field(min_length=1, max_length=500)


class BrowserFieldReconciliationApproval(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_id: str = Field(pattern=_UUID_PATTERN)
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["RECONCILE VERIFIED FIELD"]


class BrowserFieldReconciliationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_id: str = Field(pattern=_UUID_PATTERN)
    attempt_id: str = Field(pattern=_UUID_PATTERN)
    session_id: str = Field(pattern=_UUID_PATTERN)
    action_kind: BrowserActionKind
    page_fingerprint: str = Field(min_length=1, max_length=200)
    reconciliation_kind: Literal["BROWSER_FIELD_VALUE_CONFIRMED"]
    reconciled_at: datetime
    notice: str = Field(min_length=1, max_length=500)


class BrowserNavigationReconciliationPreview(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_id: str = Field(pattern=_UUID_PATTERN)
    attempt_id: str = Field(pattern=_UUID_PATTERN)
    session_id: str = Field(pattern=_UUID_PATTERN)
    navigation_scope: Literal["GREENHOUSE_STAGE", "EXACT_URL"]
    source_page_type: str = Field(min_length=1, max_length=100)
    result_page_type: str = Field(min_length=1, max_length=100)
    result_page_fingerprint: str = Field(min_length=1, max_length=200)
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    notice: str = Field(min_length=1, max_length=500)


class BrowserNavigationReconciliationApproval(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_id: str = Field(pattern=_UUID_PATTERN)
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["RECONCILE REVIEWED NAVIGATION"]


class BrowserNavigationReconciliationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_id: str = Field(pattern=_UUID_PATTERN)
    attempt_id: str = Field(pattern=_UUID_PATTERN)
    session_id: str = Field(pattern=_UUID_PATTERN)
    navigation_scope: Literal["GREENHOUSE_STAGE", "EXACT_URL"]
    source_page_type: str = Field(min_length=1, max_length=100)
    result_page_type: str = Field(min_length=1, max_length=100)
    result_page_fingerprint: str = Field(min_length=1, max_length=200)
    reconciliation_kind: Literal["BROWSER_NAVIGATION_CONFIRMED"]
    reconciled_at: datetime
    notice: str = Field(min_length=1, max_length=500)


class BrowserUploadReconciliationPreview(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_id: str = Field(pattern=_UUID_PATTERN)
    attempt_id: str = Field(pattern=_UUID_PATTERN)
    session_id: str = Field(pattern=_UUID_PATTERN)
    file_name: str = Field(min_length=1, max_length=255)
    page_type: str = Field(min_length=1, max_length=100)
    result_page_fingerprint: str = Field(min_length=1, max_length=200)
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    notice: str = Field(min_length=1, max_length=500)


class BrowserUploadReconciliationApproval(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_id: str = Field(pattern=_UUID_PATTERN)
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["RECONCILE REVIEWED UPLOAD"]


class BrowserUploadReconciliationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_id: str = Field(pattern=_UUID_PATTERN)
    attempt_id: str = Field(pattern=_UUID_PATTERN)
    session_id: str = Field(pattern=_UUID_PATTERN)
    file_name: str = Field(min_length=1, max_length=255)
    page_type: str = Field(min_length=1, max_length=100)
    result_page_fingerprint: str = Field(min_length=1, max_length=200)
    reconciliation_kind: Literal["BROWSER_UPLOAD_CONFIRMED"]
    reconciled_at: datetime
    notice: str = Field(min_length=1, max_length=500)


class BrowserSubmissionReconciliationPreview(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_id: str = Field(pattern=_UUID_PATTERN)
    attempt_id: str = Field(pattern=_UUID_PATTERN)
    session_id: str = Field(pattern=_UUID_PATTERN)
    source_page_type: str = Field(min_length=1, max_length=100)
    result_page_type: str = Field(min_length=1, max_length=100)
    result_page_fingerprint: str = Field(min_length=1, max_length=200)
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    notice: str = Field(min_length=1, max_length=500)


class BrowserSubmissionReconciliationApproval(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_id: str = Field(pattern=_UUID_PATTERN)
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["RECONCILE CONFIRMED SUBMISSION"]


class BrowserSubmissionReconciliationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation_id: str = Field(pattern=_UUID_PATTERN)
    attempt_id: str = Field(pattern=_UUID_PATTERN)
    session_id: str = Field(pattern=_UUID_PATTERN)
    source_page_type: str = Field(min_length=1, max_length=100)
    result_page_type: str = Field(min_length=1, max_length=100)
    result_page_fingerprint: str = Field(min_length=1, max_length=200)
    reconciliation_kind: Literal["BROWSER_SUBMISSION_CONFIRMED"]
    reconciled_at: datetime
    notice: str = Field(min_length=1, max_length=500)
