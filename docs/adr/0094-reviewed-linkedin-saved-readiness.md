# 0094: Reviewed LinkedIn source enters existing local readiness

Date: 2026-10-20

Status: Implemented in source; local alpha qualification is recorded separately.

## Context

The v0.83 supervised reviewer can prove one complete bounded JobPosting against the exact current LinkedIn job-detail URL, identifier, visible title, takeover session and captured page. Its review fingerprint includes observation time and identity-review evidence, so using that fingerprint as persistent posting identity would treat unchanged fresh observations as changed content. Saved Greenhouse jobs already have an immutable source, per-profile application and the requirements/evidence/eligibility/resume review chain.

## Decision

Add `linkedin-reviewed` as a distinct saved job source. A `LinkedInSavedJobReview` contains exact backend-derived normalized text and identity, a stable content fingerprint, and separate capture provenance (run, workflow, session, page, observation time and transient review hashes). Its policy, normalizer, canonical positive job ID and URL, title, employer, location, full description/hash and unevaluated status all contribute to stable content identity. Capture fields do not contribute to that identity.

`GET /portals/supervised/runs/{run_id}/linkedin/saved-source` derives the preview through the existing supervised reviewer. `POST .../linkedin/import` accepts only profile/workflow/session IDs, the exact 32-hex worker page hash and the expected 64-hex content hash. No candidate or renderer-supplied posting text reaches the browser reviewer. A missing profile or mismatched profile/workflow/session/page refuses before fresh observation. Re-observation must still prove the same capture and content.

The shared immutable importer saves JobRow, JobDiscoverySnapshotRow, a deterministic per-profile ApplicationRow and its initial DEDUPLICATED event in one transaction. Before LinkedIn writes it reserves the captured application's SQLite writer and refreshes/rechecks persisted run, profile, browser takeover, URL, page and observation. Commit failure rolls back all new records. Existing missing/inconsistent/changed source snapshots produce SOURCE_CHANGED without rewriting history. Repeated fresh observations of identical content reuse the original immutable capture and application. A separate correctly profile-bound capture can create another profile's isolated application for the same saved job. The successful response includes job, application and workflow so the desktop can verify their full linkage.

No new table or migration is needed: the existing generic source JSON and unique source/external-ID job identity support both providers. Restore's existing job-discovery history coverage is unchanged. Greenhouse's undiscriminated JSON, review hashes, identity and result shape remain compatible.

Readiness parses the snapshot according to the persisted job's source kind, validates its self-consistency and the saved row's fingerprint, then uses the same exact server-issued source spans, reviewed requirements, locked permitted-use evidence, explicit eligibility approval and immutable resume/version selection. Evidence projection records the actual source kind. Generic document selection cannot bypass readiness for either reviewed source. Unknown, contradicted, empty or ambiguous mandatory evidence retains the existing blocking policy; no keyword or AI inference is introduced.

## Consequences and limits

This is local save and document readiness only, ending at DOCUMENTS_SELECTED. Existing default-off settings, supervised execution policy and final-submission gates remain in force. No new provider search, navigation, login, form fill, upload, application submission, external message or credential action is added. LinkedIn READY requires a later separately implemented and authorized provider workflow; it must not expose Greenhouse launch.

The synthetic SQLite proposal checks covered stable observation identity, immutable collisions/tampering, strict commands, profile/capture confusion before observation, persisted-capture changes at commit, rollback, concurrent convergence, API result linkage, and the existing readiness progression and stale evidence/document refusal contracts for both providers. The implemented source also carries provider-scoped fixture coverage and controlled refusal of LinkedIn jobs at the Greenhouse service/API boundary. Exact-source desktop/backend/build/package and sanitized loopback results are recorded separately by the source owner; this ADR does not imply completed qualification. No live LinkedIn application was attempted by the proposal checks.
