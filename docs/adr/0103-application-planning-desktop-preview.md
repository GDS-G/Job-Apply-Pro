# 0103: Desktop application planning previews

Status: Accepted

The supervised portal panel exposes the backend observed employer-route and full-application assessments as read-only previews. Authenticated local API requests carry the captured page fingerprint. Main-process IPC accepts only desktop main-frame senders, strict run UUIDs, bounded control keys and page fingerprints. Unknown or malformed input is rejected before backend access.

The renderer binds pending responses to candidate profile, workflow, run, browser session, URL, page fingerprint, run state and availability. Context changes invalidate pending responses and previous previews; repeated clicks cannot issue duplicate requests. Returned page identity and authorization flags must match before rendering. Portal text and destination URLs are escaped React text, never HTML or actionable links. Backend failures use a neutral refresh message rather than rendering raw error details.

A plan grants no navigation, origin approval, field write, upload or submission permission. Execution remains explicitly unavailable in this panel, regardless of whether an assessment reports a supported form or readiness to advance. Existing separately reviewed actions are unaffected. No production capability flags or allowed origins change.

The same boundary supports the read-only seven-board assessment. It additionally verifies the returned run and browser-session identities, source URL/origin, page fingerprint and read-only flags. Job posting, application modes, destinations, form gaps and unverified confirmation stages are rendered as text only. The backend owns current USER_TAKEOVER/session and terminal-state policy.

## Explicit common-step execution

Existing approved-field and Greenhouse form-action buttons now pass through the common full-application step endpoint. Before the existing cancel-default native dialog opens, main rechecks the current plan and exact action/control. Field execution requires an existing user-confirmed binding for the same application and captured page; uploads and navigation keep their existing Greenhouse readiness, document and preview chain. The dialog includes the exact plan fingerprint. Confirmation phrases remain unchanged and are attached only after explicit approval. No raw approval object is accepted from the renderer. Main validates the strict approval union and returned scope; each run has at most one active review/dispatch. There are no automatic retries.

Successful or uncertain operations require explicit recapture in the renderer before another step. Candidate/run/session/page changes invalidate returned UI updates. The common path does not execute final submissions or generic ATS uploads/navigation, and the preview panel remains non-executable. Existing final-submission gates remain separate.

## Exact scheduled grants

The same native field/GH dialogs offer a separate scheduling choice. Main fetches server-owned saved-source/profile/configuration scope, retains the unchanged approved operation, and requires an explicit cancel-default choice of 24-hour or 7-day expiry. The dialog discloses destination origin, action, profile, selected schedule/timezone and revisions, possible immediate eligibility when today's time already passed, and the one-use/revocable/non-final scope. Creation never dispatches a browser action. Returned grants are checked against the exact reviewed approval.

A dedicated grant panel provides scoped lists/reports and explicit native-confirmed revoke/run-due actions with exact grant revision. Run-due refreshes context and plan before confirmation and shares the per-run lock with direct steps. Uncertain results disable local repeated dispatch and require report refresh/capture. Renderer never submits a raw approval object or grants broad application permission. Grant creation does not enable app polling; polling requires the separate opt-in below.

## App-lifetime polling opt-in

App-wide polling is a separate cancel-default native confirmation using current CAS revision and the exact enable/disable phrase. Enable discloses 30-second checks of existing exact grants across all profiles, possible immediate due admission, open-app requirement, reset to disabled on restart, and no operating-system task, new grants/answers/credentials or final submissions. Disable fences only new admissions; already admitted/in-flight work is not canceled or undone. Grant creation does not enable polling. The UI reports availability, active step count and retired-grant reasons.

Common-step success also requires operation_verified=true from the backend's exact operation evidence. A returned run alone is insufficient. Unverified outcomes surface as capture-required errors and are never automatically retried.

## Local saves from all configured boards

A captured job-detail assessment exposes a typed local-save action for LinkedIn, Indeed, Dice, CareerBuilder, Monster, Glassdoor and ZipRecruiter. The main process rereads the workflow, exact run and backend-owned source; a cancel-default native dialog shows the provider, posting and candidate. Renderer-supplied descriptions, hashes or import results are not authority. Same-run dialogs are serialized, and changed or destroyed windows cannot carry an approval into a save. Backend capture guards and canonical source deduplication remain authoritative.

The returned local application is selected only when its source content and profile match. Stale captures, canceled dialogs, changed candidate/run/session or unmounts cannot switch the displayed workspace. Readiness accepts each versioned saved source while preserving the separate Greenhouse-only launch gate. Saving does not navigate a provider, transmit candidate information or submit an application.
