# ADR 0116: Schedule-bound application continuation

Status: Accepted
Date: 2026-11-07

## Decision

A distinct native desktop review may authorize one invocation of an existing bounded application authorization at one exact schedule occurrence. Saving a recurring configuration, issuing an application authorization, or enabling the older exact-step polling control does not create this grant. The desktop displays the candidate, application/job, provider, exact origin, browser profile/session, account fingerprint, pinned resume, reviewed answer fields, schedule occurrence and revision, UTC-day job cap, original step/navigation/time limits and expiry. Cancel is the default. A second fresh backend review after the dialog must match the original snapshot. Renderer-supplied fingerprints, confirmation phrases or effect instructions are rejected. UI scope changes and explicit cleanup cancel unfinished reviews.

The encrypted grant pins the original application authorization and revision, its current application-wide receipt journal fingerprint, the candidate's schedule and budget revisions, canonical job identity, planned occurrence and process runtime epoch. Its public admission identity is authenticated inside the encrypted payload and must equal the stored owner token. Approval creates only PENDING authority. The application-lifetime worker scans for these explicitly approved grants every 30 seconds. It constructs no browser service for future grants or when execution flags are unavailable. A due occurrence may start immediately after approval; the app must remain open. A process restart or restored older grant requires new native review and cannot resume pending or admitted work automatically.

Admission uses one SQLite immediate transaction to revalidate current candidate, source, account, document, answers, original authority, journal, schedule, budget and exact due occurrence; reserve the shared candidate/canonical-job identity; charge the current UTC-day dispatch budget; enforce the per-occurrence job cap; and transition the one-use grant to ADMITTED. Competing workers cannot admit the same grant twice. Reservations remain consumed after blocked, uncertain or interrupted runs. An existing canonical reservation is not reused automatically across exact-step or full-application scheduling paths.

After admission the existing ApplicationCoordinator and ApplicationFieldDriver execute reviewed fields, pinned resume upload and supported native Next transitions, including the existing verified navigation-continuation chain. No approvals are fabricated and no original limits or checks are weakened. A scheduling wrapper checks the grant, candidate, schedule, budget, expiry and execution availability before each capture, effect and continuation. Revoking the scheduled grant or pausing/changing its schedule stops later operations; an already in-flight effect cannot be undone. The separate original application authority is not silently revoked. Unknown questions, login, challenges, legal controls, unsupported navigation, changed account/source/evidence/resume/answers, final review and uncertainty retain the existing holds. This grant never authorizes final submission.

Reports retain the coordinator's exact outcome and verified-step count. An attempted or held application is never labeled submitted. There is no API endpoint to repeat a scheduled run and no automatic retry of uncertain or admitted effects. A transport/persistence failure leaves the durable admission barrier intact. The panel displays pending/current-runtime status, reports and explicit revocation. Restart-held grants remain visible and revocable.

## Existing exact-step worker corrections

Schedule and budget reads now belong to each grant's exception-isolation boundary, so one failing candidate cannot skip later grants in a page. The worker reads a fresh clock for each grant, and the exact-step service reads current admission time after preflight rather than using an old tick timestamp. This preserves expiry and UTC-day budget accounting after a slow preceding operation.

## Persistence and restore

Migration 0038 adds scheduled_application_grants after 0037. Payloads use the context scheduled-application:{id}:v1. Existing occurrence and reservation tables provide shared durable deduplication and budget accounting. Non-empty downgrade is refused. Restore includes the table as an exact preservation root, authenticates header/payload equality and original historical authority revision, and requires an exact occurrence plus candidate/canonical reservation for every admitted or terminal grant. Current authority, schedule or budget may legitimately have advanced or been revoked since the historical review; restore must preserve that history without refreshing eligibility or reactivating it.

## Verification and remaining scope

Synthetic tests exercise three real native Next URL transitions and six verified steps under one scheduled authority, stopping at final review; due/not-due selection and DST gaps; duplicate workers and restart; uncertainty; schedule pause and revocation; modal cancellation, exact post-dialog review, renderer scope isolation; and restore rejection of missing reservations, altered owners or substituted authority. No live provider is contacted or application submitted.

This is executable scheduling for already reviewed applications. It is not recurring search authorization, automatic selection/approval of newly discovered jobs, final-submission authority, an operating-system background service, or live-provider qualification. Those remain separate capabilities and must not be inferred from this grant or from offline recurring configuration flags.
