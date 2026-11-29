"""Ephemeral exact href capabilities owned exclusively by one browser worker.

References are evidence, not permission. The caller must obtain origin admission
and create an isolated target session before using the returned private URL.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from job_apply_pro.domain.browser import (
    BrowserControlKind,
    BrowserObservation,
    BrowserObservedControl,
    BrowserObservedTarget,
)
from job_apply_pro.services.application_observation import is_exact_unique_control


class OpaqueTargetError(ValueError):
    """Static privacy-safe failure. Never include a destination URL."""


def safe_target_url(raw: str, source_url: str) -> tuple[str, str]:
    try:
        parsed = urlsplit(raw)
        source = urlsplit(source_url)
        if (
            not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or len(raw) > 16_384
            or any(ord(c) < 32 for c in raw)
            or "\\" in raw
        ):
            raise ValueError
        host = parsed.hostname.lower()
        source_host = (source.hostname or "").lower()
        loopbacks = {"localhost", "127.0.0.1", "::1"}
        fixture = host in loopbacks and source_host in loopbacks
        if parsed.scheme != "https" and not (parsed.scheme == "http" and fixture):
            raise ValueError
        if (
            host == "localhost" or host.endswith((".localhost", ".local", ".internal"))
        ) and not fixture:
            raise ValueError
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and not address.is_global and not fixture:
            raise ValueError
        port = parsed.port
        host_port = f"[{host}]" if ":" in host else host
        if port is not None:
            host_port += f":{port}"
        origin = f"{parsed.scheme}://{host_port}"
        display = urlunsplit((parsed.scheme, host_port, parsed.path or "/", "", ""))
        if len(display) > 2_000:
            raise ValueError
        return origin, display
    except ValueError:
        raise OpaqueTargetError("TARGET_URL_NOT_ADMISSIBLE") from None


def _eligible(control: BrowserObservedControl, observation: BrowserObservation) -> bool:
    return (
        control.kind is BrowserControlKind.LINK
        and control.tag == "a"
        and control.visible
        and not any(
            (
                control.disabled,
                control.busy,
                control.inert,
                control.accessibility_hidden,
                control.href_download,
                control.href_has_credentials,
                control.legal_attestation,
            )
        )
        and is_exact_unique_control(control, observation.controls)
    )


@dataclass(frozen=True, repr=False)
class _PrivateTarget:
    session_id: str
    source_sequence: int
    page_fingerprint: str
    source_url: str
    source_content_proof: str
    control_key: str
    locator_json: str
    raw_href: str
    public: BrowserObservedTarget
    expires: float


class OpaqueTargetStore:
    def __init__(self, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._key = secrets.token_bytes(32)
        self._targets: dict[str, _PrivateTarget] = {}

    def _source_content_proof(self, observation: BrowserObservation) -> str:
        payload = {
            "visible_text": observation.visible_text,
            "accessibility": observation.accessibility_snapshot,
            "structured": [p.model_dump(mode="json") for p in observation.structured_job_postings],
            "authority": observation.authority_context.model_dump(mode="json")
            if observation.authority_context is not None
            else None,
        }
        return hmac.new(
            self._key, json.dumps(payload, sort_keys=True).encode(), hashlib.sha256
        ).hexdigest()

    def discard_session(self, session_id: str) -> None:
        self._targets = {
            ref: target
            for ref, target in self._targets.items()
            if target.session_id != session_id and target.expires > self._clock()
        }

    def capture(
        self,
        session_id: str,
        observation: BrowserObservation,
        raw_controls: list[dict[str, object]],
    ) -> BrowserObservation:
        self.discard_session(session_id)
        raw_by_index = {int(str(item["index"])): item for item in raw_controls if "index" in item}
        controls: list[BrowserObservedControl] = []
        for control in observation.controls:
            if not _eligible(control, observation) or len(self._targets) >= 1_000:
                controls.append(control.model_copy(update={"observed_target": None}))
                continue
            raw = raw_by_index.get(control.index, {})
            href = str(raw.get("resolvedHref", raw.get("resolved_href", "")))
            try:
                origin, display = safe_target_url(href, observation.url)
            except OpaqueTargetError:
                controls.append(control.model_copy(update={"observed_target": None}))
                continue
            assert control.locator is not None
            reference = secrets.token_urlsafe(32)
            digest = hmac.new(self._key, href.encode(), hashlib.sha256).hexdigest()
            public = BrowserObservedTarget(
                reference=reference,
                origin=origin,
                display_url=display,
                fingerprint=digest,
                source_sequence=observation.sequence,
            )
            self._targets[reference] = _PrivateTarget(
                session_id,
                observation.sequence,
                observation.page_fingerprint,
                observation.url,
                self._source_content_proof(observation),
                control.control_key,
                control.locator.model_dump_json(),
                href,
                public,
                self._clock() + 300,
            )
            controls.append(control.model_copy(update={"observed_target": public}))
        return observation.model_copy(update={"controls": controls})

    def consume(
        self,
        *,
        reference: str,
        session_id: str,
        source_sequence: int,
        source_page_fingerprint: str,
        approved_origin: str,
        live_observation: BrowserObservation,
        live_href: str,
    ) -> str:
        # Single-use even on mismatch. No auto retry after an ambiguous handoff.
        target = self._targets.pop(reference, None)
        if target is None or target.expires <= self._clock():
            raise OpaqueTargetError("TARGET_REFERENCE_EXPIRED_OR_CONSUMED")
        matching = [c for c in live_observation.controls if c.control_key == target.control_key]
        if (
            target.session_id != session_id
            or target.source_sequence != source_sequence
            or target.page_fingerprint != source_page_fingerprint
            or target.page_fingerprint != live_observation.page_fingerprint
            or target.source_url != live_observation.url
            or target.source_content_proof != self._source_content_proof(live_observation)
            or approved_origin != target.public.origin
            or len(matching) != 1
            or not _eligible(matching[0], live_observation)
            or matching[0].locator is None
            or matching[0].locator.model_dump_json() != target.locator_json
            or not hmac.compare_digest(target.raw_href.encode(), live_href.encode())
        ):
            raise OpaqueTargetError("TARGET_REFERENCE_NO_LONGER_MATCHES")
        return target.raw_href
