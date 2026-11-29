# Recurring read-only saved-search discovery

## Authority and workflow

This feature is separate from one-use search capture and every application authorization. A user first opens the exact saved search, reviews its existing account, captures the page and closes that browser session. Within five minutes, a native standing-plan review can approve daily first-page searches for the exact candidate, saved policy revision, account binding revision, browser engine/profile/origins and worker account fingerprint. A preview by itself does nothing. Approval uses a strict phrase, exact fingerprint and revision. No one-use account/application approvals are generated internally.

The standing plan is limited to 31 days, 31 occurrences, one page per occurrence, the saved policy result limit (maximum 100), and a hard shared candidate limit of 20 launches per UTC day. Schedule planning reuses the existing IANA-zone/DST rules. The schedule identity is the pinned policy ID, so reapproval cannot repeat the same policy's same local-day occurrence. Only today's due slot is considered; slots before plan creation and missed-day backlogs do not execute. This is an app-open timer, not a Windows background service.

## Real browser boundary

The worker uses the existing `BrowserRuntimeService.create_search_session` and `SearchSessionAuthority` boundary. The standing repository validates an exact durably claimed occurrence at runtime admission. Browser startup uses `start_search_session`, observation uses the existing worker's structured evidence extraction, and cleanup uses `stop_session`. The saved-search namespace continues to reject application actions, generic navigation, form filling and restart. Existing exact-URL navigation/redirect guards remain unchanged.

No listing-page fingerprint is pinned across days. Account fingerprint and browser profile/origins are pinned. Each occurrence has a fresh browser session and current page fingerprint. The existing account fingerprint is worker-lifetime HMAC evidence over cookies/storage, so account/token/storage changes conservatively hold rather than silently broaden authority. Worker/process restart cannot reactivate a plan. Login, challenges, unknown page states, changed URL/account/profile, private employer context and incomplete structured evidence hold the run. No account login, challenge solving or provider validation is implied.

## Durable admission, results and retention

Migration 0039 adds encrypted `recurring_search_grants` and `recurring_search_occurrences`. SQLite `BEGIN IMMEDIATE` serializes exact-revision approval, claims, budgets and result deduplication. Admission commits before browser launch. An unfinished CLAIMED or UNCERTAIN occurrence blocks future launches for that account, including replacement plans. No automatic replay/release/reconciliation is attempted. Pause/revocation invalidates the grant immediately; resumption requires a new explicit plan. Results are committed only after rechecking capability, current pins and grant ownership. Capability checks occur before claim, launch, observation and persistence; production gates require automation plus supervised-provider availability, not field execution.

Each completed occurrence retains the exact policy/account/browser session, observed page fingerprint and each canonical listing, filter assessment and disposition: NEW_ELIGIBLE, DUPLICATE, NO_MATCH or UNKNOWN. Eligibility is never inferred from missing evidence. Deduplication is candidate-scoped across saved policies and previous successful occurrences; nonmatches/unknowns do not prevent a later evidence-backed eligible result. Results are stable input for separately implemented local import/preparation. They create no job/application records, application approvals, external forms or submissions by themselves.

Every grant and occurrence is retained as authority/replay evidence; downgrade refuses to drop nonempty tables. Backup/restore must preserve existing rows exactly, validate authenticated index/payload provenance, and never revive old runtime authority or erase consumed claims, uncertainties or deduplication results. No raw cookies, credentials or account identifiers are persisted here.

## Verification scope

Focused tests cover explicit review/CAS, recurring changed-page capture, no-replay, shared budgets, canonical deduplication, UNKNOWN/nonmatching evidence, account/navigation/challenge holds, mid-observation changes, pause/revoke, expiry, restart, uncertain launch, concurrent claims, strict authenticated API and additive migration/downgrade retention. A real Chromium test crosses production runtime/worker search boundaries, serves every request from loopback synthetic fixtures, executes two separately admitted occurrences and verifies new/duplicate results without application effects. These tests are not live-provider qualification. Full regression/package validation is owned by the integration pass.
