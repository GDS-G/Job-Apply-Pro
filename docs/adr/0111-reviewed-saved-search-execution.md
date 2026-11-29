# ADR 0111: First-class reviewed saved-search capture

Status: Accepted for explicit native-reviewed single-page capture; not autonomous provider qualification.

## Independent search workflow

A candidate may search before a job or application exists. Migration 0036 adds `candidate_search_executions` instead of fabricating a job/application. A search execution owns the reserved workflow name `saved-search:<execution UUID>` and a unique preallocated browser-session UUID. It pins the enabled candidate, immutable policy and binding revisions, existing browser engine/profile, exact origin set, exact saved URL including query, and page/result budgets. Greenhouse API collection is not included in this browser path.

The encrypted payload uses `search-execution:{id}:v1`. Header and typed payload identifiers, revisions, state and timestamps must agree. Payloads are limited to 2 MB. Full policy/account pins, review hashes/expiry, worker account-context hashes, and result evidence/provenance are retained. No raw cookies, storage values, credentials, or authentication tokens are stored in the search record. Results do not approve requirements, create jobs/applications, or confer application authority.

## Two distinct native reviews

The main-frame-only desktop bridge obtains a default-Cancel review to open the exact saved URL in the existing profile. A dedicated internal `create_search_session` validates durable OPENING authority immediately before startup. Generic session creation cannot claim the reserved namespace. The active profile must match this execution's exact session identity; the generic AVAILABLE-profile rule is unchanged.

After the browser opens, a second native review asks the user to inspect the visible existing account. Its fresh worker-lifetime browser/account/exact-URL fingerprints and page fingerprint are pinned. A fresh read-only capture rechecks these, the policy/account pins, candidate lifecycle, browser lifecycle, origin and URL before accepting results. Account or page drift, challenges, missing/partial structured evidence, and unsupported sources hold without eligible results. Refreshing a stale local snapshot to prepare a new account review is read-only, not permission to act.

Both native reviews freeze input and reject subframes, repeated clicks, expiry, candidate/configuration changes and canceled/dismissed panels. A renderer cannot supply an already-approved flag or invoke the raw approval endpoints through preload. Backend authenticated APIs still revalidate exact durable state and compare-and-swap revisions.

## No application or pagination capability

Runtime and worker independently deny every generic browser action and restart for the reserved immutable search-workflow identity, regardless of caller purpose flags or application permits. Only exact initial document navigation, observation and explicit close are supported. Document redirects/navigation outside the exact saved URL are blocked before following them. Search sessions do not publish opaque employer targets, accept downloads, or write browser traces. Ordinary non-document page resources still load as part of the approved page request.

Search capture supports at most 100 complete structured postings inside existing 500 KB script/graph limits; ordinary application parsing retains its default of five. Identical duplicate listing identities are deduplicated, conflicting evidence holds. Results are further bounded by the saved max_results. Missing filter fields remain UNKNOWN and never eligible. Empty structured metadata is not evidence of zero jobs.

This slice never follows Next links. Query-redacted or otherwise observed pagination is reported as PAGINATION_NOT_AUTHORIZED, and additional configured pages are explicitly truncated. It does not reconstruct hidden URLs or reuse employer/application navigation permits. A future bounded pagination slice requires its own fresh worker-owned opaque exact targets and independent page-by-page admission.

## Crash, replay and restore

PREPARED -> OPENING -> AWAITING_ACCOUNT -> CAPTURING -> COMPLETED is compare-and-swap controlled. Launch failure with uncertain outcome is UNCERTAIN; capture failure is HELD. OPENING/CAPTURING/UNCERTAIN never auto-retry and block new same-binding admissions. Policy/profile changes are checked again before dispatch and after capture. A process-random runtime epoch makes prior-process executable reviews unusable after restart/restore, without rewriting their historical rows. Historical views show a fresh-review hold; completed provenance remains readable. No browser restart is silently substituted for review.

The search record and browser observations replace application checkpoints for search-only workflows. The browser stays open after capture until explicitly closed. Central backup/restore/retention must include the exact candidate-scoped execution history and authenticated payload closure, preserve it read-only, and never resurrect dispatch authority. Downgrade refuses while retained search records exist.

## Validation and limitations

Fixture tests cover actual headless browser capture on loopback with a disposable profile, the real runtime/repository startup boundary, exact-query capture, immutable action/restart guards, two-stage review, account/page drift, replay, uncertain launch, candidate scope, UNKNOWN/truncation, native cancellation and repeated navigation. No real providers, sign-ins, credentials or existing user profiles are used. No capability flags are enabled. `execution_available` remains false for autonomous configuration/scheduling. Real provider pages without qualified complete structured listings still hold; this is not a claim that every live board is production-qualified.

## Exact restore closure

Schema 0036 has 63 preserved tables. Search executions are exact-set roots and their encrypted payloads are authenticated against all plaintext header fields. A reserved search workflow is admitted only for its own execution and browser session; it cannot substitute for an application workflow. Browser actions and generic external-effect claims on a search-only session are rejected. Early uncertain launch history may lack a browser row, but account-review and completed capture provenance may not.

Old policy/account pins remain historical facts after legitimate configuration revisions. Same-revision configuration must match exactly; newer configuration does not rewrite or reactivate old reviews. Runtime epoch, expiry, current account state, and current eligibility are enforced at use, not changed during restore. Tests cover source-less history, expired epochs, browser ownership/origin changes, encrypted/header corruption, current-policy reassignment, and stale backups that omit retained captures.
