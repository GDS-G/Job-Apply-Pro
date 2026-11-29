# ADR-0093: Reviewed LinkedIn structured job posting

Status: Proposed implementation; exact source/package qualification pending.

## Context

The v0.82 identity review binds one canonical LinkedIn job URL, positive job ID,
visible H1 and captured page. The inherited v0.83 work adds employer, location
and description from JSON-LD. Portal metadata is untrusted and must not grant
browser action, persistence or import authority. A malformed metadata record must
not prevent an otherwise usable generic browser observation.

## Decision

The worker reads at most 20 `application/ld+json` script texts, each at most
250,000 characters and at most 500,000 characters in aggregate. Python parses the
texts without executing JavaScript from metadata. Duplicate object keys, malformed
JSON, unsupported graph/type/field shapes, overflowing bounds, ambiguous
locations, or more than five postings make structured evidence incomplete.
Incomplete evidence returns an empty posting list and cannot authorize review.
Generic observation remains available. Graphs are bounded to 20 entries per list,
four nested graph levels and 100 visited objects per script. Values are refused
rather than truncated or coerced from objects into misleading strings.
Structured URL credentials, query/fragment components, unsupported schemes and
nondefault ports are refused before metadata enters an observation; sensitive
URL values are not returned even when later posting review would reject them.

Description HTML is converted by the standard Python `HTMLParser`; no browser
document is constructed and resource references are never fetched. Block and
line-break boundaries are preserved as normalized text lines for readable review
and future exact requirement spans. Script/style/template/head/noscript
text is excluded. Description output is bounded to 50,000 characters, titles and
employers to 200, and locations to 200. A remote label requires exact
`TELECOMMUTE` metadata.

Structured records and the completeness flag join the page fingerprint. Earlier
captures must be captured again after upgrading. No schema migration is needed:
observation JSON is additive, and older observations default to incomplete
structured evidence.

The GET-only review first proves fresh v0.82 identity, rechecks the current stored
capture and then observes again. Run, browser session, exact URL, page
fingerprint and LinkedIn JOB_DETAIL/JOB_EXTRACTION classification must remain
bound. Exactly one complete posting must match the visible title and carry at
least one explicit canonical URL or job identifier; every supplied identity must
match. The review fingerprint includes normalized details, description hash and
fresh identity fingerprint. The identity fingerprint is from this request's
internal fresh proof, not a previously displayed identity review.

The TypeScript contract, authenticated backend client, UUID-validating IPC,
sandboxed preload and renderer carry the same typed review. The renderer rejects
another run/session/URL/fingerprint and displays descriptions as text. The user
can review identity or posting details independently. A posting review imports
nothing, persists nothing and performs no LinkedIn action.

## Qualification

Required fixtures cover valid nested metadata; wrong field types; duplicate keys;
all count/length/graph bounds; inert resource-bearing descriptions and preserved
text boundaries; stale or concurrently replaced captures; duplicate postings;
missing/mismatched identifiers; authenticated GET behavior; UUID IPC admission;
renderer stale/cross-session refusal and escaped text rendering. Complete source,
desktop, dependency, package and delivered-runtime gates must be recorded for the
exact final checkpoint before qualification is claimed.

Production portals and final submission remain disabled. This controlled
contract does not establish live LinkedIn compatibility, provider permission,
owner-account acceptance, signing, installed-Windows behavior or full product
completion. Reviewed local source import and the grounded readiness/resume
selection workflow remain a separate implementation slice.
