"""Observed application destinations. No browsing, redirect expansion or origin grants."""

import hashlib
import ipaddress
import json
import re
from collections.abc import Iterable
from urllib.parse import urljoin, urlsplit

from pydantic import AnyHttpUrl

from job_apply_pro.domain.application_routing import ApplicationRoute, ApplicationRouteMode
from job_apply_pro.domain.browser import BrowserControlKind, BrowserObservation
from job_apply_pro.domain.portals import PortalKind


class ApplicationRoutingError(ValueError):
    pass


_PORTAL_HOSTS: tuple[tuple[PortalKind, tuple[str, ...]], ...] = (
    (PortalKind.LINKEDIN, ("linkedin.com",)),
    (PortalKind.INDEED, ("indeed.com",)),
    (PortalKind.DICE, ("dice.com",)),
    (PortalKind.GLASSDOOR, ("glassdoor.com",)),
    (PortalKind.CAREERBUILDER, ("careerbuilder.com",)),
    (PortalKind.MONSTER, ("monster.com",)),
    (PortalKind.ZIPRECRUITER, ("ziprecruiter.com",)),
    (PortalKind.GREENHOUSE, ("boards.greenhouse.io", "job-boards.greenhouse.io")),
    (PortalKind.WORKDAY, ("myworkdayjobs.com", "workday.com")),
    (PortalKind.TALEO, ("taleo.net",)),
)
_BOARD_PORTALS = frozenset(kind for kind, _ in _PORTAL_HOSTS[:7])
_APPLY_LABEL = re.compile(
    r"^(?:(?:apply(?: now| for (?:this )?job)?)(?: (?:on|at|via) .{1,160})?"
    r"|(?:start|continue)(?: (?:your|the))? application)$",
    re.I,
)


def route_fingerprint(payload: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def application_url(value: str, *, plain: bool = False) -> tuple[str, str]:
    """Validate a public HTTPS destination without fetching or resolving its host."""
    try:
        if (
            not value
            or len(value) > 2000
            or "\\" in value
            or any(ord(char) <= 32 or ord(char) == 127 for char in value)
        ):
            raise ValueError
        parsed = urlsplit(value)
        host = (parsed.hostname or "").casefold()
        if (
            parsed.scheme != "https"
            or not host
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in {None, 443}
            or (plain and (parsed.query or parsed.fragment))
            or "." not in host
            or host.endswith((".local", ".localhost", ".internal", "."))
        ):
            raise ValueError
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ApplicationRoutingError("IP-address application destinations are unsupported")
        normalized = str(AnyHttpUrl(value))
        return normalized, f"https://{host}"
    except ValueError:
        raise ApplicationRoutingError(
            "Application destinations require bounded public HTTPS URLs"
        ) from None


def portal_for_url(value: str) -> PortalKind:
    normalized, _ = application_url(value)
    host = (urlsplit(normalized).hostname or "").casefold()
    for portal, domains in _PORTAL_HOSTS:
        if any(host == domain or host.endswith(f".{domain}") for domain in domains):
            return portal
    return PortalKind.COMPANY_CAREERS


def resolve_application_route(
    source_portal: PortalKind,
    observation: BrowserObservation,
    control_key: str,
    *,
    approved_origins: Iterable[str] = (),
) -> ApplicationRoute:
    source_url, source_origin = application_url(observation.url)
    if source_origin != observation.origin or portal_for_url(source_url) is not source_portal:
        raise ApplicationRoutingError("Source portal and exact observed origin must agree")
    if observation.page_type not in {"JOB_DETAIL", "APPLICATION_LAUNCH"} or observation.modals:
        raise ApplicationRoutingError(
            "Capture an unobstructed job-detail or application-launch page"
        )
    controls = [item for item in observation.controls if item.control_key == control_key]
    if len(controls) != 1:
        raise ApplicationRoutingError("Application routing requires exactly one observed control")
    control = controls[0]
    if (
        control.kind is not BrowserControlKind.LINK
        or control.tag != "a"
        or not control.visible
        or control.disabled
        or control.busy
        or control.inert
        or control.accessibility_hidden
        or control.legal_attestation
        or control.repeat_count != 1
        or control.locator is None
        or control.href_download
        or control.href_has_query
        or control.href_has_fragment
        or control.href_has_credentials
    ):
        raise ApplicationRoutingError(
            "Application route needs a unique visible direct link with no redacted URL components"
        )
    label = (control.label or control.text).strip()
    if not _APPLY_LABEL.fullmatch(label):
        raise ApplicationRoutingError(
            "The exact observed link is not an application launch control"
        )
    href = control.resolved_href or control.href
    if not href:
        raise ApplicationRoutingError("Application destination was not observed")
    target_url, target_origin = application_url(urljoin(source_url, href), plain=True)
    if control.href and control.resolved_href:
        raw_target, _ = application_url(urljoin(source_url, control.href), plain=True)
        if raw_target != target_url:
            raise ApplicationRoutingError("Observed relative and resolved destinations disagree")
    if target_url == source_url:
        raise ApplicationRoutingError("Application launch did not identify a new destination")
    target_portal = portal_for_url(target_url)
    approved = set(approved_origins)
    missing = ["Review the exact destination and use a separately admitted launch action."]
    if target_origin not in approved:
        missing.append("Approve this exact destination origin before any navigation or data entry.")
    if target_portal is PortalKind.GREENHOUSE:
        missing.append("Complete the source-bound Greenhouse readiness and reviewed launch chain.")
    else:
        missing.append("Capture the destination form and verify the employer and job identity.")
    payload: dict[str, object] = {
        "policy_version": "observed-application-route-v1",
        "source_portal": source_portal.value,
        "target_portal": target_portal.value,
        "application_mode": (
            ApplicationRouteMode.BOARD_HOSTED.value
            if target_portal in _BOARD_PORTALS
            else ApplicationRouteMode.FULL_APPLICATION.value
        ),
        "source_url": source_url,
        "source_page_fingerprint": observation.page_fingerprint,
        "control_key": control_key,
        "label": label,
        "target_url": target_url,
        "target_origin": target_origin,
        "requires_origin_approval": target_origin not in approved,
        "navigation_authorized": False,
        "missing_requirements": missing,
    }
    return ApplicationRoute.model_validate(
        payload | {"route_fingerprint": route_fingerprint(payload)}
    )
