"""Bounded, network-inert interpretation of untrusted JobPosting JSON-LD."""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlsplit

from job_apply_pro.domain.browser import BrowserStructuredJobPosting

MAX_SCRIPTS = 20
MAX_SCRIPT_LENGTH = 250_000
MAX_TOTAL_LENGTH = 500_000
MAX_RECORDS = 5
_BLOCKS = {
    "p",
    "div",
    "br",
    "li",
    "ul",
    "ol",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "section",
    "article",
    "blockquote",
    "pre",
    "table",
    "tr",
    "th",
    "td",
    "dl",
    "dt",
    "dd",
}


class _DescriptionText(HTMLParser):
    """Decode text without constructing a browser document or fetching resources."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._hidden: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "template", "noscript", "head"}:
            self._hidden.append(tag)
        if not self._hidden and tag in _BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._hidden:
            if tag == self._hidden[-1]:
                self._hidden.pop()
            return
        if tag in _BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._hidden:
            self.parts.append(data)


def _text(value: object, limit: int, *, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError("Unsupported or oversized structured text")
    value.encode("utf-8")
    if any(ord(character) < 32 and character not in "\t\n\r" for character in value):
        raise ValueError("Structured text contains unsupported control characters")
    normalized = " ".join(value.split())
    if not normalized:
        if optional:
            return None
        raise ValueError("Required structured text is empty")
    return normalized


def _description(value: object) -> str:
    if not isinstance(value, str) or len(value) > 100_000:
        raise ValueError("Unsupported or oversized structured description")
    value.encode("utf-8")
    if any(ord(character) < 32 and character not in "\t\n\r" for character in value):
        raise ValueError("Structured description contains unsupported control characters")
    parser = _DescriptionText()
    parser.feed(value)
    parser.close()
    result = "\n".join(
        normalized
        for line in "".join(parser.parts).splitlines()
        if (normalized := " ".join(line.split()))
    )
    if not result or len(result) > 50_000:
        raise ValueError("Structured description is empty or oversized")
    return result


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON property")
        result[key] = value
    return result


def _location(value: object, location_type: object) -> str | None:
    if isinstance(value, list):
        if len(value) != 1:
            raise ValueError("Multiple structured locations require separate review")
        value = value[0]
    if value is not None:
        if not isinstance(value, dict):
            raise ValueError("Unsupported structured location")
        address = value.get("address")
        if isinstance(address, str):
            return _text(address, 200)
        if not isinstance(address, dict):
            raise ValueError("Structured location has no supported address")
        country = address.get("addressCountry")
        if isinstance(country, dict):
            country = country.get("name")
        parts = [
            _text(item, 80, optional=True)
            for item in (
                address.get("streetAddress"),
                address.get("addressLocality"),
                address.get("addressRegion"),
                address.get("postalCode"),
                country,
            )
        ]
        return _text(", ".join(part for part in parts if part), 200)
    types = location_type if isinstance(location_type, list) else [location_type]
    if len(types) > 20 or any(item is not None and not isinstance(item, str) for item in types):
        raise ValueError("Unsupported structured location type")
    return "Remote" if any(item == "TELECOMMUTE" for item in types) else None


def _public_job_identity_query(value: str) -> bool:
    """Allow only documented public job keys, never arbitrary query values.

    Inspect the raw query rather than parse_qs so duplicate, encoded or hidden
    components cannot be normalized into an allowed identity.
    """
    parsed = urlsplit(value)
    if parsed.scheme != "https":
        return False
    host = parsed.hostname
    path = parsed.path.rstrip("/")
    if host in {"indeed.com", "www.indeed.com"}:
        return path == "/viewjob" and re.fullmatch(r"jk=[a-fA-F0-9]{16}", parsed.query) is not None
    if host in {"glassdoor.com", "www.glassdoor.com"}:
        return (
            re.fullmatch(r"/job-listing/[A-Za-z0-9_-]+\.htm", path) is not None
            and re.fullmatch(r"jl=[0-9]{6,20}", parsed.query) is not None
        )
    if host in {"ziprecruiter.com", "www.ziprecruiter.com"}:
        return (
            re.fullmatch(r"/jobs/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+", path) is not None
            and re.fullmatch(r"jid=[a-fA-F0-9]{16,64}", parsed.query) is not None
        )
    return False


def _source_url(value: object) -> str | None:
    result = _text(value, 2_000, optional=True)
    if result is None:
        return None
    parsed = urlsplit(result)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or ("?" in result and not _public_job_identity_query(result))
        or "#" in result
        or any(character.isspace() for character in result)
        or parsed.port not in {None, 443 if parsed.scheme == "https" else 80}
    ):
        raise ValueError("Structured URL must not expose credentials or sensitive URL components")
    return result


def _posting(value: dict[str, Any]) -> BrowserStructuredJobPosting:
    organization = value.get("hiringOrganization")
    if not isinstance(organization, dict):
        raise ValueError("Structured employer must be an organization")
    identifier = value.get("identifier")
    if isinstance(identifier, dict):
        identifier = identifier.get("value")
    title = _text(value.get("title"), 200)
    employer = _text(organization.get("name"), 200)
    assert title is not None and employer is not None
    return BrowserStructuredJobPosting(
        title=title,
        employer=employer,
        location=_location(value.get("jobLocation"), value.get("jobLocationType")),
        description=_description(value.get("description")),
        source_url=_source_url(value.get("url")),
        identifier=_text(identifier, 200, optional=True),
    )


def parse_structured_job_postings(
    scripts: list[str | None], *, complete: bool, max_records: int = MAX_RECORDS
) -> tuple[list[BrowserStructuredJobPosting], bool]:
    """Fail closed for partial, ambiguous or unsupported metadata; never mutate a page."""

    if (
        not complete
        or not 1 <= max_records <= 100
        or len(scripts) > MAX_SCRIPTS
        or any(value is None or len(value) > MAX_SCRIPT_LENGTH for value in scripts)
        or sum(len(value or "") for value in scripts) > MAX_TOTAL_LENGTH
    ):
        return [], False
    postings: list[BrowserStructuredJobPosting] = []
    try:
        for source in scripts:
            if source is None or not source.strip():
                continue
            parsed = json.loads(source, object_pairs_hook=_unique_object)
            roots = parsed if isinstance(parsed, list) else [parsed]
            if len(roots) > 20:
                raise ValueError("Too many structured roots")
            pending = [(value, 0) for value in roots]
            visited = 0
            while pending:
                value, depth = pending.pop(0)
                visited += 1
                if not isinstance(value, dict) or depth > 4 or visited > 100:
                    raise ValueError("Unsupported structured graph")
                graph = value.get("@graph")
                if graph is not None:
                    if not isinstance(graph, list) or len(graph) > 20:
                        raise ValueError("Unsupported structured graph")
                    pending.extend((item, depth + 1) for item in graph)
                raw_types = value.get("@type", [])
                types = raw_types if isinstance(raw_types, list) else [raw_types]
                if len(types) > 20 or any(not isinstance(item, str) for item in types):
                    raise ValueError("Unsupported structured type")
                if any(item.casefold() == "jobposting" for item in types):
                    postings.append(_posting(value))
                    if len(postings) > max_records:
                        raise ValueError("Too many structured postings")
    except (ValueError, TypeError, RecursionError):
        return [], False
    return postings, True
