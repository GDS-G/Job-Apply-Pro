"""Read-only structured listing extraction from an already captured board page."""

from datetime import datetime, timedelta

from job_apply_pro.domain.board_adapters import BoardStage
from job_apply_pro.domain.browser import BrowserControlKind, BrowserObservation
from job_apply_pro.domain.recurring_workflows import require_aware
from job_apply_pro.domain.search_policy import (
    ProviderAccountBinding,
    SearchListingEvidence,
    exact_origin,
)
from job_apply_pro.portals.board_adapters import BoardAdapter, BoardAdapterError
from job_apply_pro.services.search_discovery import ObservedSearchPage


def observe_search_page(
    observation: BrowserObservation,
    binding: ProviderAccountBinding,
    *,
    now: datetime,
    first_page_only: bool = False,
) -> ObservedSearchPage:
    """Interpret evidence only; never follow links, click, create sessions or log in."""
    age = require_aware(now) - require_aware(observation.observed_at)
    if age < timedelta(0) or age > timedelta(minutes=5):
        raise BoardAdapterError("Search observation is stale or future dated")
    adapter = BoardAdapter(binding.portal)
    assessment = adapter.assess(observation)
    if assessment.stage != BoardStage.SEARCH:
        raise BoardAdapterError("An observed search page is required")
    if (
        exact_origin(observation.url) not in binding.allowed_origins
        or not observation.structured_job_postings_complete
    ):
        raise BoardAdapterError("Search evidence is incomplete or outside account scope")
    listings: list[SearchListingEvidence] = []
    seen: dict[str, SearchListingEvidence] = {}
    for posting in observation.structured_job_postings:
        if not posting.source_url:
            raise BoardAdapterError("Listing has no observed source URL")
        identity = adapter.identify_job(posting.source_url)
        if exact_origin(identity.canonical_url) not in binding.allowed_origins or (
            posting.identifier is not None
            and posting.identifier.casefold() != identity.external_id.casefold()
        ):
            raise BoardAdapterError("Listing identity is inconsistent")
        item = SearchListingEvidence(
            portal=binding.portal,
            canonical_url=identity.canonical_url,
            page_fingerprint=observation.page_fingerprint,
            title=posting.title,
            employer=posting.employer,
            location=posting.location,
            description=posting.description,
            remote=None,
        )
        if identity.canonical_url in seen:
            if not first_page_only or seen[identity.canonical_url] != item:
                raise BoardAdapterError("Duplicate listing identity is ambiguous")
            continue
        seen[identity.canonical_url] = item
        listings.append(item)
    if first_page_only:
        return ObservedSearchPage(
            source_url=observation.url,
            page_fingerprint=observation.page_fingerprint,
            listings=listings,
            next_url=None,
        )
    candidates = [
        control
        for control in observation.controls
        if control.kind == BrowserControlKind.LINK
        and control.tag.lower() == "a"
        and control.visible
        and not control.accessibility_hidden
        and not control.disabled
        and not control.inert
        and not control.busy
        and (control.label or control.text).strip().casefold() in {"next", "next page"}
    ]
    if len(candidates) > 1:
        raise BoardAdapterError("Search pagination is ambiguous")
    next_url = None
    if candidates:
        control = candidates[0]
        next_url = control.resolved_href
        if (
            not next_url
            or control.href_has_query
            or control.href_has_credentials
            or control.href_has_fragment
            or control.href_download
            or exact_origin(next_url) != observation.origin
        ):
            raise BoardAdapterError("Pagination is not a safe observed same-origin link")
    return ObservedSearchPage(
        source_url=observation.url,
        page_fingerprint=observation.page_fingerprint,
        listings=listings,
        next_url=next_url,
    )
