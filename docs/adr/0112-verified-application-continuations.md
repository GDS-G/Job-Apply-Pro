# ADR 0112: Exact native Next continuations for bounded application grants

Status: Accepted
Date: 2026-11-05

## Context

A native per-application approval already limits the exact saved job, application,
profile, readiness, answers, immutable resume, browser/account identity, origin,
steps, navigation count, duration, expiry and separate final review. The initial
exact URL and private employer binding revision could not advance after a proven
Next, forcing another approval for each legitimate form URL.

## Decision

Keep the original grant context, request, approval phrase and issue time immutable.
Append at most the originally approved navigation count (hard maximum 20) typed
continuations to existing encrypted authorization revision records. An effective
context derives only the exact new URL fingerprint and, for a private employer,
one revision of the same binding. No new table, HTTP continuation endpoint or
caller-supplied approval/context is introduced. Existing payloads have no
continuations; original review fingerprints remain unchanged.

After a durable VERIFIED navigation receipt, the trusted driver consumes its
privately retained exact browser result once. Direct sources require the runtime's
single-use confirmed dispatch scope, the exact operation/control, unchanged
browser/profile/engine/account/origin, native structural/stage advancement, a
fresh matching observation and the same exact saved provider job identity.
Source, readiness, evidence, candidate, reviewed answer and document pins are
revalidated. A generic same-origin URL, matching title, or expected job without
current exact identity is insufficient. Existing Greenhouse exact-source URL
rules are not broadened.

For private employer destinations, the existing employer continuation consumes
the native proof once with the exact expected application runtime authority.
The application continuation validates that new binding's exact prior revision,
action, source page and URL linkage. It never consumes the proof a second time.
If a later application check fails after that employer binding append, the old
application grant remains unchanged and held; no retry or fresh approval is
fabricated.

A verified Next without its continuation blocks further effects under that grant,
even when a SPA keeps the same URL. Failed, missing or uncertain evidence never
advances authority. Unknown questions, login, challenge, assessment, legal
attestation and final-submission boundaries remain explicit holds. There is no
final-submit action variant, and no runtime feature flag is enabled here.

The coordinator reloads the exact appended revision after each successful Next.
Receipts always authenticate the immutable historical authorization revision and
its effective context, rather than the current head. Revocation appends one
terminal revision and preserves the full history.

## Restore and verification

Read-only restore validates bounded contiguous revisions, immutable original
approval, exact historical receipt context, unique browser action linkage,
structural Next proof, browser/account/URL scope, one confirmed external-effect
attempt, timestamps, receipt-result digest and exact keyed dispatch/native-key
claim for that receipt. Private continuations additionally close over the exact
employer binding revision already authenticated by employer restore. Restore
never refreshes, activates, clears, retries or repairs authority.

Synthetic tests cover multi-URL execution to final review, stale revisions,
revocation, scope/receipt mismatch, missing proof, same-URL failure holds, exact
saved-board identity, employer one-use consumption, and missing or altered
historical actions, claims, receipts, revisions and effect evidence. All browser
fixtures are synthetic and no provider is contacted.
