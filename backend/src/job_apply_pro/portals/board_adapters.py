"""Bounded job-board observations; no network or browser actions.

A plan is not execution authority. Every control must be re-observed before an
existing reviewed executor uses it. Employer links go through application_routing.
"""

from __future__ import annotations

import contextlib
import hashlib
import ipaddress
import json
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from job_apply_pro.domain.board_adapters import (
    BoardAdapterAssessment,
    BoardApplicationMode,
    BoardDisposition,
    BoardFormPlan,
    BoardJobIdentity,
    BoardLaunchRoute,
    BoardStage,
)
from job_apply_pro.domain.browser import (
    BrowserControlKind,
    BrowserObservation,
    BrowserObservedControl,
)
from job_apply_pro.domain.portals import PortalJobPosting, PortalKind


class BoardAdapterError(ValueError):
    """The captured source is outside the bounded adapter contract."""


@dataclass(frozen=True)
class _BoardSpec:
    hosts: frozenset[str]
    quick_labels: frozenset[str]
    full_labels: frozenset[str]
    search_paths: frozenset[str]


_SPECS = {
    PortalKind.LINKEDIN: _BoardSpec(
        frozenset({"linkedin.com", "www.linkedin.com"}),
        frozenset({"easy apply"}),
        frozenset({"apply", "apply now", "apply on company website"}),
        frozenset({"/jobs", "/jobs/search", "/jobs/collections"}),
    ),
    PortalKind.INDEED: _BoardSpec(
        frozenset({"indeed.com", "www.indeed.com", "smartapply.indeed.com", "apply.indeed.com"}),
        frozenset({"apply now", "easily apply", "apply with your indeed resume"}),
        frozenset({"apply", "apply on company site", "apply on company website"}),
        frozenset({"/jobs"}),
    ),
    PortalKind.DICE: _BoardSpec(
        frozenset({"dice.com", "www.dice.com"}),
        frozenset({"easy apply", "quick apply"}),
        frozenset({"apply", "apply now", "apply on company site", "apply on company website"}),
        frozenset({"/jobs", "/jobs/search"}),
    ),
    PortalKind.CAREERBUILDER: _BoardSpec(
        frozenset({"careerbuilder.com", "www.careerbuilder.com"}),
        frozenset({"quick apply", "easy apply"}),
        frozenset({"apply", "apply now", "apply on company website", "apply on company site"}),
        frozenset({"/jobs", "/jobs/search"}),
    ),
    PortalKind.MONSTER: _BoardSpec(
        frozenset({"monster.com", "www.monster.com"}),
        frozenset({"quick apply", "easy apply"}),
        frozenset({"apply", "apply now", "apply on company website", "apply on company site"}),
        frozenset({"/jobs", "/jobs/search", "/jobs/search/"}),
    ),
    PortalKind.GLASSDOOR: _BoardSpec(
        frozenset({"glassdoor.com", "www.glassdoor.com"}),
        frozenset({"easy apply"}),
        frozenset({"apply", "apply now", "apply on employer site", "apply on company website"}),
        frozenset({"/Job/jobs.htm", "/Job/index.htm"}),
    ),
    PortalKind.ZIPRECRUITER: _BoardSpec(
        frozenset({"ziprecruiter.com", "www.ziprecruiter.com"}),
        frozenset({"1-click apply", "one-click apply", "quick apply"}),
        frozenset({"apply", "apply now", "apply on company website", "apply on company site"}),
        frozenset({"/jobs-search", "/jobs"}),
    ),
}
SUPPORTED_BOARDS = tuple(_SPECS)
_NEXT_LABELS = frozenset({"next", "continue", "review", "review application", "save and continue"})
_SUBMIT_LABELS = frozenset({"submit", "submit application", "send application", "apply"})
_ONE_CLICK_LABELS = frozenset({"1-click apply", "one-click apply"})
_FORM_TYPES = frozenset(
    {"APPLICATION_FORM", "DOCUMENT_UPLOAD", "QUESTIONNAIRE", "SUBMISSION_REVIEW"}
)
_FIELD_KINDS = frozenset(
    {
        BrowserControlKind.TEXT,
        BrowserControlKind.TEXT_AREA,
        BrowserControlKind.EMAIL,
        BrowserControlKind.TELEPHONE,
        BrowserControlKind.NUMBER,
        BrowserControlKind.DATE,
        BrowserControlKind.SELECT,
        BrowserControlKind.RADIO_GROUP,
        BrowserControlKind.CHECKBOX,
    }
)
_FORM_HEADING = re.compile(
    r"\b(?:apply to|application|contact info(?:rmation)?|work experience|education|"
    r"resume|résumé|additional questions|screening questions)\b",
    re.I,
)
_REVIEW_HEADING = re.compile(r"\b(?:review (?:your )?application|review and submit)\b", re.I)
_CONFIRMATION = re.compile(
    r"\b(?:application (?:was |has been )?(?:submitted|sent|received))\b", re.I
)
_CHALLENGES = (
    ("CAPTCHA", re.compile(r"\b(?:captcha|security check|verify (?:that )?you are human)\b", re.I)),
    ("MFA", re.compile(r"\b(?:verification code|two.factor|one.time (?:code|password))\b", re.I)),
    ("LOGIN", re.compile(r"^(?:sign in|log in|login)(?:\b|$)", re.I | re.M)),
    (
        "ASSESSMENT",
        re.compile(
            r"\b(?:complete (?:an? |the )?assessment|take (?:an? |the )?assessment)\b", re.I
        ),
    ),
)


def _normalized(value: str) -> str:
    return " ".join(value.split()).casefold()


def _label(control: BrowserObservedControl) -> str:
    return (control.label or control.text or control.group_label).strip()


def _url(value: str) -> tuple[str, str]:
    """Validate HTTPS without accepting URL parser normalization of unsafe bytes."""
    if (
        not value
        or len(value) > 2000
        or "\\" in value
        or any(ord(char) <= 32 or ord(char) == 127 for char in value)
    ):
        raise BoardAdapterError("Source URL contains unsupported characters")
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in {None, 443}
        ):
            raise ValueError
        host = parsed.hostname.casefold()
        if not re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", host) or "." not in host:
            raise ValueError
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError
        if host.endswith((".localhost", ".local", ".internal")):
            raise ValueError
        return host, f"https://{host}"
    except ValueError:
        raise BoardAdapterError("Source URL must use an ordinary HTTPS host") from None


def _available(control: BrowserObservedControl) -> bool:
    return (
        control.visible
        and not control.disabled
        and not control.read_only
        and not control.busy
        and not control.inert
        and not control.accessibility_hidden
        and control.repeat_count == 1
        and control.locator is not None
        and control.locator.exact
    )


def _satisfied(control: BrowserObservedControl) -> bool:
    return (
        control.will_validate
        and control.constraint_satisfied
        and not control.accessible_invalid
        and not control.legal_attestation
    )


def _fingerprint(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class BoardAdapter:
    """Build a current-page plan without claiming live compatibility or authority."""

    def __init__(self, portal: PortalKind) -> None:
        if portal not in _SPECS:
            raise BoardAdapterError(f"No bounded board adapter is implemented for {portal.value}")
        self.portal = portal
        self.spec = _SPECS[portal]

    def identify_job(self, url: str) -> BoardJobIdentity:
        host, _ = _url(url)
        parsed = urlsplit(url)
        if host not in self.spec.hosts or parsed.fragment:
            raise BoardAdapterError("Job URL is outside the provider identity contract")
        try:
            query = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=30)
        except ValueError:
            raise BoardAdapterError("Job URL has too many query fields") from None
        if any(len(values) != 1 for values in query.values()):
            raise BoardAdapterError("Job URL has ambiguous query fields")
        identifier: str | None = None
        path = parsed.path.rstrip("/")
        if self.portal is PortalKind.LINKEDIN:
            match = re.fullmatch(r"/jobs/view/([1-9][0-9]{0,18})", path)
            if match:
                identifier = match.group(1)
                if "currentJobId" in query and query["currentJobId"] != [identifier]:
                    raise BoardAdapterError("LinkedIn job identities disagree")
                canonical = f"https://www.linkedin.com/jobs/view/{identifier}"
        elif self.portal is PortalKind.INDEED and host in {"indeed.com", "www.indeed.com"}:
            key = query.get("jk", [""])[0]
            if path == "/viewjob" and re.fullmatch(r"[a-fA-F0-9]{16}", key):
                identifier = key.lower()
                canonical = f"https://www.indeed.com/viewjob?jk={identifier}"
        elif self.portal is PortalKind.DICE:
            match = re.fullmatch(
                r"/job-detail/([a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12})", path
            )
            if match:
                identifier = match.group(1).lower()
                canonical = f"https://www.dice.com/job-detail/{identifier}"
        elif self.portal is PortalKind.CAREERBUILDER:
            match = re.fullmatch(r"/job/(J[A-Z0-9]{10,30})", path)
            if match:
                identifier = match.group(1)
                canonical = f"https://www.careerbuilder.com/job/{identifier}"
        elif self.portal is PortalKind.MONSTER:
            match = re.fullmatch(
                r"/job-openings/[a-zA-Z0-9_-]+--"
                r"([a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12})",
                path,
            )
            if match:
                identifier = match.group(1).lower()
                canonical = f"https://www.monster.com{path}"
        elif self.portal is PortalKind.GLASSDOOR:
            key = query.get("jl", [""])[0]
            if re.fullmatch(r"/job-listing/[a-zA-Z0-9_.-]+", path) and re.fullmatch(
                r"[1-9][0-9]{5,19}", key
            ):
                identifier = key
                canonical = f"https://www.glassdoor.com{path}?jl={identifier}"
        elif self.portal is PortalKind.ZIPRECRUITER:
            key = query.get("jid", [""])[0]
            if re.fullmatch(r"/jobs/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+", path) and re.fullmatch(
                r"[a-fA-F0-9]{16,64}", key
            ):
                identifier = key.lower()
                canonical = f"https://www.ziprecruiter.com{path}?jid={identifier}"
        if identifier is None:
            raise BoardAdapterError("No supported canonical job identifier is present")
        return BoardJobIdentity(portal=self.portal, external_id=identifier, canonical_url=canonical)

    def extract_posting(self, observation: BrowserObservation) -> PortalJobPosting:
        """Require one complete structured posting bound to URL identity and visible h1."""
        self._validate_source(observation)
        job = self.identify_job(observation.url)
        if (
            not observation.structured_job_postings_complete
            or len(observation.structured_job_postings) != 1
        ):
            raise BoardAdapterError("Exactly one complete structured JobPosting is required")
        posting = observation.structured_job_postings[0]
        titles = [_normalized(item.text) for item in observation.headings if item.level == 1]
        if titles != [_normalized(posting.title)]:
            raise BoardAdapterError(
                "Structured posting title does not match one visible job heading"
            )
        if posting.source_url is None or self.identify_job(posting.source_url) != job:
            raise BoardAdapterError("Structured posting URL does not match the captured job")
        if (
            posting.identifier is not None
            and posting.identifier.casefold() != job.external_id.casefold()
        ):
            raise BoardAdapterError("Structured posting identifier does not match the captured job")
        return PortalJobPosting(
            external_id=job.external_id,
            employer=posting.employer,
            title=posting.title,
            location=posting.location,
            description=posting.description,
            source_url=job.canonical_url,
        )

    def _validate_source(self, observation: BrowserObservation) -> str:
        host, origin = _url(observation.url)
        if host not in self.spec.hosts or observation.origin != origin:
            raise BoardAdapterError("Observation is not bound to the exact supported board origin")
        if not observation.page_fingerprint or len(observation.controls) > 100:
            raise BoardAdapterError(
                "Observation lacks a bounded page fingerprint/control inventory"
            )
        keys = [item.control_key for item in observation.controls]
        if len(keys) != len(set(keys)):
            raise BoardAdapterError("Observed control keys are not unique")
        return origin

    def assess(
        self,
        observation: BrowserObservation,
        *,
        expected_job: BoardJobIdentity | None = None,
    ) -> BoardAdapterAssessment:
        origin = self._validate_source(observation)
        job: BoardJobIdentity | None = None
        with contextlib.suppress(BoardAdapterError):
            job = self.identify_job(observation.url)
        if expected_job is not None and (
            expected_job.portal is not self.portal
            or self.identify_job(expected_job.canonical_url) != expected_job
            or (job is not None and job != expected_job)
        ):
            raise BoardAdapterError("Captured job changed or expected job identity is invalid")
        # A prior board job alone never binds an unrelated form page to that job.
        headings = "\n".join(
            [observation.title, *(item.text for item in observation.headings), *observation.modals]
        )
        visible = [
            item for item in observation.controls if item.visible and not item.accessibility_hidden
        ]
        reasons: list[str] = []
        for challenge, pattern in _CHALLENGES:
            if observation.page_type == challenge or pattern.search(headings):
                return self._result(
                    observation,
                    origin,
                    job,
                    BoardStage.INTERVENTION,
                    BoardDisposition.USER_INTERVENTION,
                    [challenge],
                )
        if any(item.input_type == "password" for item in visible):
            return self._result(
                observation,
                origin,
                job,
                BoardStage.INTERVENTION,
                BoardDisposition.USER_INTERVENTION,
                ["LOGIN"],
            )
        if _CONFIRMATION.search(headings):
            return self._result(
                observation,
                origin,
                job,
                BoardStage.CONFIRMATION,
                BoardDisposition.CONFIRMATION_UNVERIFIED,
                ["Confirmation text alone does not prove this application's submission"],
            )

        fields = [
            item
            for item in observation.controls
            if (item.visible or item.required)
            and (
                item.kind in _FIELD_KINDS
                or item.kind
                in {
                    BrowserControlKind.FILE_UPLOAD,
                    BrowserControlKind.CUSTOM,
                    BrowserControlKind.SIGNATURE,
                    BrowserControlKind.DISCLOSURE,
                }
            )
        ]
        form_evidence = bool(fields) and (
            observation.page_type in _FORM_TYPES or bool(_FORM_HEADING.search(headings))
        )
        review_evidence = bool(_REVIEW_HEADING.search(headings))
        if form_evidence or review_evidence:
            if job is None:
                return self._result(
                    observation,
                    origin,
                    job,
                    BoardStage.UNSUPPORTED,
                    BoardDisposition.UNSUPPORTED,
                    ["Current form lacks a supported job identity; rebind before execution"],
                )
            stage = BoardStage.APPLICATION
            if review_evidence:
                stage = BoardStage.REVIEW
            elif observation.page_type == "DOCUMENT_UPLOAD" or (
                fields and all(item.kind is BrowserControlKind.FILE_UPLOAD for item in fields)
            ):
                stage = BoardStage.DOCUMENTS
            elif observation.page_type == "QUESTIONNAIRE" or re.search(
                r"\bquestions\b", headings, re.I
            ):
                stage = BoardStage.QUESTIONS
            form, reasons = self._form_plan(observation, fields)
            disposition = BoardDisposition.PLAN_AVAILABLE
            if form.intervention_control_keys:
                disposition = BoardDisposition.USER_INTERVENTION
            elif form.submission_control_key is not None:
                disposition = BoardDisposition.FINAL_SUBMISSION_GATE
            return self._result(observation, origin, job, stage, disposition, reasons, form=form)

        if job is not None:
            one_click = [
                item
                for item in visible
                if _available(item) and _normalized(_label(item)) in _ONE_CLICK_LABELS
            ]
            if one_click:
                return self._result(
                    observation,
                    origin,
                    job,
                    BoardStage.JOB_DETAIL,
                    BoardDisposition.FINAL_SUBMISSION_GATE,
                    ["One-click apply may submit immediately; it is not a navigation launch"],
                    form=BoardFormPlan(
                        submission_control_key=(
                            one_click[0].control_key if len(one_click) == 1 else None
                        )
                    ),
                )
            routes, reasons = self._launch_routes(observation, origin)
            posting = None
            try:
                posting = self.extract_posting(observation)
            except BoardAdapterError as error:
                reasons.append(str(error))
            disposition = BoardDisposition.READ_ONLY
            if routes:
                disposition = (
                    BoardDisposition.HANDOFF_REQUIRED
                    if all(item.mode is BoardApplicationMode.EMPLOYER_HANDOFF for item in routes)
                    else BoardDisposition.PLAN_AVAILABLE
                )
            else:
                reasons.append("No unique supported application launch control was observed")
            return self._result(
                observation,
                origin,
                job,
                BoardStage.JOB_DETAIL,
                disposition,
                reasons,
                routes=routes,
                posting=posting,
            )
        if urlsplit(observation.url).path.rstrip("/") in self.spec.search_paths:
            return self._result(
                observation,
                origin,
                None,
                BoardStage.SEARCH,
                BoardDisposition.READ_ONLY,
                ["Search page does not identify a selected job"],
            )
        return self._result(
            observation,
            origin,
            None,
            BoardStage.UNSUPPORTED,
            BoardDisposition.UNSUPPORTED,
            ["No supported board page contract matched"],
        )

    def _launch_routes(
        self,
        observation: BrowserObservation,
        origin: str,
    ) -> tuple[list[BoardLaunchRoute], list[str]]:
        routes: list[BoardLaunchRoute] = []
        reasons: list[str] = []
        for control in observation.controls:
            label = _label(control)
            normalized = _normalized(label)
            if normalized not in self.spec.quick_labels | self.spec.full_labels:
                continue
            if (
                control.kind not in {BrowserControlKind.LINK, BrowserControlKind.BUTTON}
                or not _available(control)
                or control.legal_attestation
            ):
                reasons.append("Application launch control is not uniquely available")
                continue
            mode = (
                BoardApplicationMode.QUICK_APPLY
                if normalized in self.spec.quick_labels
                else BoardApplicationMode.FULL_APPLICATION
            )
            target_url = target_origin = None
            if control.kind is BrowserControlKind.LINK:
                if (
                    control.href_has_query
                    or control.href_has_fragment
                    or control.href_has_credentials
                    or control.href_download
                    or not control.resolved_href
                ):
                    reasons.append(
                        "Application link destination is redacted, incomplete, or unsafe"
                    )
                    continue
                target_url = control.resolved_href
                try:
                    host, target_origin = _url(target_url)
                except BoardAdapterError:
                    reasons.append("Application link destination is outside the HTTPS contract")
                    continue
                # Defensive against model_copy fixtures bypassing normalization.
                target = urlsplit(target_url)
                if target.query or target.fragment:
                    reasons.append(
                        "Application link destination contains unreviewed URL components"
                    )
                    continue
                if host not in self.spec.hosts:
                    mode = BoardApplicationMode.EMPLOYER_HANDOFF
            if target_url is None:
                reasons.append("Button destination requires post-action observation before routing")
            routes.append(
                BoardLaunchRoute(
                    control_key=control.control_key,
                    label=label,
                    mode=mode,
                    target_url=target_url,
                    target_origin=target_origin,
                    requires_origin_review=target_origin is None or target_origin != origin,
                )
            )
        # The captured locator must resolve one element, not just have a distinct inventory key.
        signatures = [
            item.locator.model_dump_json()
            for item in observation.controls
            if item.visible and item.locator is not None
        ]
        by_key = {item.control_key: item for item in observation.controls}
        ambiguous = set()
        for route in routes:
            locator = by_key[route.control_key].locator
            if locator is None or signatures.count(locator.model_dump_json()) != 1:
                ambiguous.add(route.control_key)
        if ambiguous:
            routes = [item for item in routes if item.control_key not in ambiguous]
            reasons.append("Application launch locator is ambiguous")
        return routes, reasons

    def _form_plan(
        self,
        observation: BrowserObservation,
        fields: list[BrowserObservedControl],
    ) -> tuple[BoardFormPlan, list[str]]:
        field_keys: list[str] = []
        upload_keys: list[str] = []
        manual_keys: list[str] = []
        missing: list[str] = []
        signatures = [
            item.locator.model_dump_json()
            for item in observation.controls
            if item.visible and item.locator is not None
        ]

        def unique(control: BrowserObservedControl) -> bool:
            return (
                control.locator is not None
                and signatures.count(control.locator.model_dump_json()) == 1
            )

        for control in fields:
            if control.required and not _satisfied(control):
                missing.append(control.control_key)
            if (
                control.legal_attestation
                or control.kind
                in {
                    BrowserControlKind.SIGNATURE,
                    BrowserControlKind.DISCLOSURE,
                    BrowserControlKind.CUSTOM,
                }
                or not _available(control)
                or not unique(control)
            ):
                if (
                    control.required
                    or control.legal_attestation
                    or control.kind
                    in {
                        BrowserControlKind.SIGNATURE,
                        BrowserControlKind.DISCLOSURE,
                    }
                ):
                    manual_keys.append(control.control_key)
                continue
            if control.kind is BrowserControlKind.FILE_UPLOAD:
                upload_keys.append(control.control_key)
            elif not _satisfied(control):
                field_keys.append(control.control_key)
        next_controls = [
            item
            for item in observation.controls
            if _available(item)
            and unique(item)
            and item.kind is BrowserControlKind.BUTTON
            and not item.legal_attestation
            and _normalized(_label(item)) in _NEXT_LABELS
        ]
        submits = [
            item
            for item in observation.controls
            if _available(item)
            and unique(item)
            and item.kind is BrowserControlKind.BUTTON
            and _normalized(_label(item)) in _SUBMIT_LABELS
        ]
        reasons = [
            "Plan requires approved evidence, exact current controls, and reviewed execution"
        ]
        if len(next_controls) > 1:
            reasons.append("Multiple navigation controls are ambiguous")
        if len(submits) > 1:
            reasons.append("Multiple submission controls are ambiguous")
        if observation.validation_errors:
            reasons.append("Visible form validation errors remain")
        if missing:
            reasons.append("Required controls are not proven satisfied")
        if manual_keys:
            reasons.append("Legal, custom, or unavailable controls require intervention")
        return BoardFormPlan(
            field_control_keys=field_keys,
            upload_control_keys=upload_keys,
            intervention_control_keys=manual_keys,
            unsatisfied_required_control_keys=missing,
            navigation_control_key=next_controls[0].control_key
            if len(next_controls) == 1
            else None,
            submission_control_key=submits[0].control_key if len(submits) == 1 else None,
            ready_for_reviewed_navigation=(
                len(next_controls) == 1
                and not submits
                and not missing
                and not manual_keys
                and not observation.validation_errors
            ),
        ), reasons

    def _result(
        self,
        observation: BrowserObservation,
        origin: str,
        job: BoardJobIdentity | None,
        stage: BoardStage,
        disposition: BoardDisposition,
        reasons: list[str],
        *,
        routes: list[BoardLaunchRoute] | None = None,
        form: BoardFormPlan | None = None,
        posting: PortalJobPosting | None = None,
    ) -> BoardAdapterAssessment:
        result = BoardAdapterAssessment(
            portal=self.portal,
            source_url=observation.url,
            source_origin=origin,
            page_fingerprint=observation.page_fingerprint,
            stage=stage,
            disposition=disposition,
            job=job,
            posting=posting,
            launch_routes=routes or [],
            form=form,
            reasons=reasons,
            assessment_fingerprint="0" * 64,
        )
        payload = result.model_dump(mode="json", exclude={"assessment_fingerprint"})
        # Bind even ignored/blocked controls and validation states, not just chosen keys.
        payload["observed_controls"] = [
            item.model_dump(mode="json") for item in observation.controls
        ]
        payload["validation_errors"] = observation.validation_errors
        return result.model_copy(update={"assessment_fingerprint": _fingerprint(payload)})
