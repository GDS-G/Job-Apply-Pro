# Windows release and rollback runbook

## v0.85 private-alpha qualification

The active candidate is **Integrated Windows Private Alpha `v0.85.0-alpha.1`**,
schema `20261108_0040`. Freeze one source commit after dependency/security
maintenance, then record current source, package, and installed-app outcomes in
the [production-readiness audit](production-readiness-audit.md). Historical
v0.84 source counts, the November 7 portable validation package, and v0.82 NSIS
hashes do not qualify this candidate.

The private package uses `com.jobapplypro.desktop.privatealpha`, product name
**Job Apply Pro Private Alpha**, a separate workspace identity, output directory
`release/private-alpha`, and no update feed. Its expected installer is
`Job-Apply-Pro-Private-Alpha-0.85.0-alpha.1-x64.exe`. Keep the ordinary signed
release configuration separate. Leave signing secrets absent for this unsigned
private qualification; do not dispatch the signed-release workflow.

The [December 10 qualification record](architecture/2026-12-10-private-alpha-qualification.md)
now identifies runtime commit `50f6af5642d2dca84ca68580750bbb61b009d8e2`, the
available unsigned installer and its SHA-256, 3,359 backend passes at 88.57%
coverage, 1,101 desktop passes, both passed backend smokes, both passed
delivered-runtime protocols, and the installed local checks. Actual reinstall
preserves the separate fixture's database/protected-key hashes. Ordinary
installed-shell startup/restart and synthetic-profile persistence pass through
Windows Explorer; reopening the separate fixture after reinstall was not run.
The earlier direct Codex-hosted launch encountered MSIX-virtualized AppData and
existing redirect safety blocked that host path. Follow the qualification record's
explicit pending/unrun rows rather than inferring full release acceptance from
the procedure below. Physical restore was staged but not applied during the
installed local smoke.

1. Run the source/static/version/security gates below against the frozen
   candidate. Record exact command outcomes, warnings, dependency findings and
   any accepted limits. Re-run affected gates after fixes.
2. Run `pnpm package:private-alpha` to provision the frozen backend, browser
   worker, full Chromium runtime, desktop and private NSIS package. Verify the
   delivered browser executable, not just a developer's cached headless shell.
3. Run `scripts/test_packaged_backend.ps1` against the built backend and again
   with `-BackendDirectory release/private-alpha/win-unpacked/resources/backend`.
   Run the package-only supervisor and recovery-controller protocols against
   the delivered executable. Record artifact sizes, SHA-256 values, and
   Authenticode status; compare built/delivered backend and worker bytes.
4. Install the private candidate side by side in a separate directory. Confirm
   its own empty workspace, build label, backend readiness, default-off
   capabilities and absent update feed. Exercise local profile/document/job
   preparation and tracking using controlled data. Close/reopen, backup and
   recovery checks must preserve data and ownership boundaries.
5. Record native dialogs, Windows key protection, notifications/accessibility,
   browser availability, network loss, database lock, write denial/storage
   pressure, sleep/resume and uninstall/reinstall only when actually tested.
   Unrun rows remain open. Never replace an existing user workspace or clear a
   recovery barrier to obtain a pass.
6. Keep live accounts, provider approval, final real-application submission,
   signed updates and rollback as separate acceptance. Begin a provider pilot
   only after the isolated package boundary works.

The source includes seven-board reviewed discovery/import and application
machinery, but live markup, account state, quick/full entry, employer redirects,
uploads and final confirmation must each be validated per provider. Refer to
[provider readiness gates](architecture/2026-11-08-provider-readiness-gates.md)
and [ADR-0119](adr/0119-integrated-windows-private-alpha.md).

### Browser and SSL packaging checks

`build_browser.ps1` provisions Chromium into a fresh ignored
`artifacts/browser-runtime-staging-<id>` directory and verifies its full browser
executable before promotion to `apps/desktop/browser-dist`. The previous build
cache is retained recoverably as `artifacts/browser-runtime-previous-<id>`;
historical browser revisions must not be included in the delivered bundle.
Build targets must remain resolved inside the repository and must not be
reparse points. A failed new build is not permission to use an unrelated cache
as acceptance evidence.

The packaged-backend smoke sets `PLAYWRIGHT_BROWSERS_PATH` to the matching
built or installer-delivered bundle. Confirm that both smoke invocations use
their intended browser files instead of the workstation's default Playwright
cache. The second invocation qualifies the actual delivered copy.

When the selected build Python distribution's `ssl.py` requires the adjacent
`codex-rejected-cas.pem` rejection policy, the PyInstaller specification carries
that optional data into the same frozen standard-library location. Preserve the
existing verification policy; do not disable certificate verification to clear
a smoke failure. The initial v0.85 packaged smoke failed during `SSLContext`
initialization because the file was absent. Bundling the existing policy data
addresses that packaging defect. The rebuilt built/delivered smoke runs passed
as recorded in the current qualification evidence; retain the initial failure
and its packaging correction as separate history.

## Historical v0.82 candidate-specific checks

For Reviewed LinkedIn Job Identity `v0.82.0-alpha.1`, freeze one source checkpoint and prove that the browser observer records only bounded visible H1-H3 text and binds it into the page fingerprint. Exercise an exact LinkedIn supervised takeover on a recognized `JOB_DETAIL`/`JOB_EXTRACTION` page with a query-free, fragment-free HTTPS URL matching `/jobs/view/<positive decimal id>` and exactly one visible H1. Verify the review returns only the canonical URL, external ID, normalized title, run/session/page identifiers, observation timestamp, fixed notice, and deterministic review fingerprint. Prove the service performs no browser action and persists no job or page content. Inject changed URL/fingerprint, wrong portal or classification, active/stopped sessions, foreign origin, nondefault port, embedded credentials, query, fragment, alternate or zero-prefixed path, missing/duplicate H1, overlong heading, malformed UUID, and renderer result mismatch; all must fail closed. Re-run the historical supervised-link, Greenhouse, reconciliation, restore, packaging, and delivered-runtime gates. Do not use a live account as fixture evidence, transfer v0.81 package results, or enable a production portal.

Exact source checkpoint `a5a0014c4d10c137e45b9b8862d332377df39fb1` passes 1,991 backend tests at 86.58% coverage across 18,319 statements and 535 default desktop tests with two package-only opt-ins skipped. Ruff lint/format passes 243 files; strict mypy passes 211 files. Package Prettier, oxlint, TypeScript, contracts, the production Electron build, both dependency audits and changed-content marker scans pass. Pip-audit skips only the unpublished editable local backend at `0.82.0a1`. Package-source checkpoint `6146df73a257cd6029cb081cb73ea2ee7a5bd1b6` passes both packaged-backend smokes and the 2/2 delivered supervisor/recovery protocols. The local NSIS installer is 189,286,456 bytes with SHA-256 `E089A40F9D14A146DA43603A617DF6D42E2E29720CC246E8ED2494DFDEB35CC2`; built and delivered backend/worker copies are byte-identical and every executable remains unsigned. The protected signed-release command fails closed without the owner certificate. See the readiness audit for the complete artifact inventory. Authenticode signing, physical installed-Windows tests, signed update/rollback, protected integrations, and authorized LinkedIn legal/terms and live-provider acceptance remain owner/release-lab gates.

## Historical v0.81 candidate-specific checks

For Reviewed Greenhouse Contenteditable Single-Select `v0.81.0-alpha.1`, freeze one source checkpoint and prove that `greenhouse-form-execution-contract/2` admits only an input or a live contenteditable `div`/`span` with exact combobox/listbox semantics, expanded state, one controlled visible listbox, unique nonempty enabled option labels, a semantic locator and every inherited state/topology/legal guard. Verify `widgetContenteditable` normalizes to the backend and shared contract without capturing the selected value. Exercise an ARIA-labelledby contenteditable fixture through its exact role/name locator, one scoped option click and normalized-text `VALUE_EQUALS` postcondition. Then remove `contenteditable` after observation and require a pre-click fail-closed uncertain result with no retry. Give a contenteditable element a page-defined `value` property without changing displayed text and require postcondition failure; only native input/textarea/select values may use that property. Inject collapsed, hidden, disabled, readonly, busy, inert, accessibility-hidden, repeated, conditional, legal, signature, multiselect, unowned/multiple-listbox, duplicate-label and unsupported-element cases; all remain manual or reject before dispatch. Re-run the historical input widget, native fields, upload/navigation/submission actions, every recovery contract, restore gates, package smokes and both delivered protocols. Do not transfer v0.80 evidence or enable a production portal.

Exact source checkpoint `633b29f2f703e2e9b98724527df8ee9c52ab70c8` passes 1,979 backend tests at 86.57% coverage across 18,260 statements and 531 default desktop tests with two package-only opt-ins skipped. Ruff lint/format passes 243 files; strict mypy passes 211 files. Package Prettier, oxlint, TypeScript, contracts, the production Electron build, both dependency audits and changed-content marker scans pass. Pip-audit skips only the unpublished editable local backend at `0.81.0a1`. Package-source checkpoint `efc717d794e08cb0ca07f5b87909e52ba04926b8` passes both packaged-backend smokes and the 2/2 delivered supervisor/recovery protocols. The local NSIS installer is 189,279,814 bytes with SHA-256 `F5B188603E1FB12432DBF0B97917C46CB30F1BC7E385C8C6F4C48BB4A781EE54`; built and delivered backend/worker copies are byte-identical and every executable remains unsigned. See the readiness audit for the complete artifact inventory. Authenticode signing, physical installed-Windows tests, signed update/rollback, protected integrations and authorized live-provider acceptance remain owner/release-lab gates.

## Historical v0.80 candidate-specific checks

For Reviewed Browser Link Navigation `v0.80.0-alpha.1`, freeze one source checkpoint and prove candidate derivation accepts only one uniquely keyed visible, enabled native anchor on the current supervised non-Greenhouse page. Inject query, fragment, embedded credential, download, JavaScript/non-HTTP(S), already-current, foreign-origin, cross-portal, duplicate, hidden, disabled, busy, inert, accessibility-hidden, overlong and stale targets; each must receive no navigation authority. Verify observations contain no query value, fragment value, username or password. Preview must bind exact backend-observed policy/run/session/portal/origins/source page/control/label/target evidence. The native dialog must default to Cancel and show only the backend label plus safe origin/path. Approval must reobserve after resume, reject a changed review, and dispatch exactly one standard direct `NAVIGATE` with exact `URL_EQUALS` and no locator, value, file, coordinates or elevated confirmation. Inject redirects, failed postconditions and worker-response loss; require intervention or the v0.79 no-replay reconciliation path, never a second navigation. Re-run historical Greenhouse actions/reconciliation, restore, package smokes and both delivered protocols. Never enable a production portal or transfer v0.79 evidence. Signed, physical, update/rollback and authorized live-portal checks remain separate release-owner gates.

Exact source checkpoint `8efe54361d881a50312d82f936d0ad24331132f7` passes 1,969 backend tests at 86.55% coverage across 18,252 statements and 531 default desktop tests with two package-only opt-ins skipped. Ruff lint/format passes 243 files; strict mypy passes 211 files. Package Prettier, oxlint, TypeScript, contracts, the production Electron build, both dependency audits and changed-content marker scans pass. Pip-audit skips only the unpublished editable local backend at `0.80.0a1`. Package-source checkpoint `81b7a104eb6125ce3426ae4429616ff5a93f5417` passes both packaged-backend smokes and the 2/2 delivered supervisor/recovery protocols. The local NSIS installer is 189,278,929 bytes with SHA-256 `19EDB7E308C1F124EF2257382EC6CB5B88FAA65399FAE3E0667C90CE8A7CC731`; every executable remains unsigned. See the readiness audit for the complete exact artifact inventory. Never publish this unsigned candidate or transfer v0.79 evidence.

## Historical v0.79 candidate-specific checks

For Reviewed Browser Exact URL Reconciliation `v0.79.0-alpha.1`, freeze one candidate and verify only a standard direct `NAVIGATE` with a different explicit allowlisted HTTP(S) target and exact `URL_EQUALS` postcondition receives encrypted pre-dispatch reconciliation intent. Inject worker-response loss and require preview plus approval to independently prove the exact target URL/origin, changed page fingerprint, bounded result page type and worker-maintained `previous_action = NAVIGATE`. Inject `URL_CONTAINS`, redirect/inexact URL, already-current target, wrong/foreign origin, unchanged fingerprint, missing/wrong prior action, stale approval, mixed/tampered restore payload, replaced attempt, unavailable worker, arbitrary link click and older action. Every case must remain consumed and unresolved without navigation replay. Verify the original operation/action/attempt stay `UNCERTAIN`, only reconciliation terminalizes, the session stays in takeover, full URLs remain outside the public preview, the Cancel-default native dialog distinguishes `EXACT_URL` from `GREENHOUSE_STAGE`, and the renderer exposes only the generic review control for a matching session. Re-run historical Greenhouse field/stage/upload/submission reconciliation, Reference ATS navigation, authenticated restore, package smokes and both delivered protocols. Never enable a production portal or transfer v0.78 evidence. Signed, physical, update/rollback and authorized live-portal checks remain separate release-owner gates.

Exact source checkpoint `5b7c59ea9a2c1bacc037ef953b2635ad44a53e17` passes 1,961 backend tests at 86.52% coverage across 18,091 statements and 526 default desktop tests with two package-only opt-ins skipped. Static, production-build, dependency-audit and changed-content marker gates pass. Candidate checkpoint `0ec4bd1ef2189fca1f7aee2c2e1d63f74b1cd8d5` passes both packaged-backend smokes and the 2/2 delivered supervisor/recovery protocols. Its local NSIS installer is 189,263,908 bytes with SHA-256 `BCEFA53D8611CD740AC937B2F9240CB25178AD1A0DB36FA7415FAE0F7B0EE95B`; every executable remains unsigned. See the readiness audit for the complete exact artifact inventory. Do not reuse an intermediate run or any v0.78 artifact, and never publish this unsigned candidate.

## Historical v0.78 candidate-specific checks

For Reviewed Browser Submission Reconciliation `v0.78.0-alpha.1`, freeze one candidate and verify exact Greenhouse final-submit intent is encrypted before dispatch, response-loss handling never replays the click, and preview plus approval independently prove the same origin, changed page fingerprint, recognized confirmation page/capability, required confirmation text and one bounded provider identifier. Verify the original operation and only attempt remain `UNCERTAIN`, only the separate reconciliation terminalizes, saved/public/renderer output exposes no raw identifier, and the desktop performs the existing read-only supervised capture only while the confirmation remains current so the run records `SUBMISSION_CONFIRMED` and stops. Inject absent/duplicate/malformed identifiers, missing confirmation signals, wrong/foreign origins, unchanged pages, stale approvals, unsupported adapter semantics, replaced attempts, unavailable workers and post-reconciliation capture failure. Require safe recoverability without submit replay. Verify authenticated API/client/IPC identity, Cancel-default native review, kind-specific renderer control, exact restore authentication and regression safety for field/navigation/upload reconciliation. Package and protocol checks must run against both built and installer-delivered copies. Never enable production Greenhouse or transfer v0.77 evidence. Signed, physical, update/rollback and authorized live-portal checks remain separate release-owner gates.

Exact source checkpoint `bc27a4a50583d11c2606929b129f15dd24dbfb2e` passes 1,942 backend tests at 86.57% coverage across 18,016 statements and 525 default desktop tests with two package-only opt-ins skipped. Static, production-build, dependency-audit and changed-content marker gates pass. Candidate checkpoint `6d53dffcc08f672ad799a6a05b77481cd03abfb5` passes both package smokes and both delivered supervisor/recovery protocols. The local NSIS candidate is unsigned; its SHA-256 is `FAAE4BACE0CE10DBADC67EA7243379E34AAE9778CAFE0ABC8654A260E15524EC`. Use the readiness-audit hashes and never treat this evidence as permission to publish.

## v0.77 candidate-specific checks

For Reviewed Browser Upload Reconciliation `v0.77.0-alpha.1`, freeze one candidate and verify exact staged-byte hashing, path redaction, plaintext cleanup, pre-dispatch intent, response-loss handling, same-stage filename proof, same-fingerprint/absent/duplicate refusal, approval-time reproof, immutable uncertain history, API/client/IPC identity, Cancel-default native review, kind-specific renderer control and exact restore authentication. Inspect all saved/public/support output for paths, document bytes, credentials and encrypted intent. Package and protocol checks must run against both built and installer-delivered copies. Never claim provider receipt from a filename, replay the upload, enable production Greenhouse, or transfer v0.76 evidence. Signed, physical, update/rollback and authorized live-portal checks remain separate release-owner gates.

Exact source checkpoint `22fe11e7276089a46b65f3ec0a41d566a45ebfc5` passes 1,926 backend tests at 86.59% coverage across 17,853 statements and 521 default desktop tests with two package-only opt-ins skipped. Static, production-build, dependency-audit and tracked-marker gates pass. Candidate checkpoint `909c3fe6d579881bedc9ffb2c5e60c22c5840646` passes both package smokes and both delivered supervisor/recovery protocols. The local NSIS candidate is unsigned; use the readiness-audit hashes and never treat this evidence as permission to publish.

## v0.76 candidate-specific checks

For Reviewed Browser Navigation Reconciliation `v0.76.0-alpha.1`, verify the frozen candidate proves the pre-dispatch intent, response-loss path, later-stage reconciliation, same-page/confirmation refusal, approval-time reproof, immutable uncertain history, authenticated API, strict client/IPC identifiers, cancel-default native review, kind-specific renderer control, and restore-history validation. Package and protocol checks must run against the exact delivered copies. Do not promote a changed page or URL as success, enable production Greenhouse, or transfer v0.75 evidence. Signed, physical, update/rollback, and authorized live-portal checks remain separate release-owner gates.

Exact source checkpoint `22435b2847ad481e5423c0a97767e85f9cc4f410` passes 1,909 backend tests at 86.64% coverage across 17,636 statements and 516 default desktop tests with two explicit package-only opt-ins skipped. Candidate checkpoint `00effd641a928fe33f69d8b70baae939d2319214` passes both packaged-backend smokes and the 2/2 delivered supervisor/recovery protocols. The local NSIS candidate remains unsigned; use the readiness-audit hashes and never treat this evidence as permission to publish.

## Signed-publication prerequisites

- Clean protected release branch and version synchronized across `VERSION`, `build.json`, Python, npm packages, UI, health responses, and changelog.
- Node 24, pnpm 11, Python 3.12, supported Windows runner, and frozen dependency lock.
- Repository Actions secrets `WIN_CSC_LINK` and `WIN_CSC_KEY_PASSWORD` configured for the authorized GDS-G Windows certificate. These are signing-certificate values, never portal, email, or GitHub account credentials.
- The release is initiated manually by the solo `@GDS-G` maintainer through an exact version tag or `workflow_dispatch`. A required reviewer is optional and is not configured while the project has one maintainer.
- The maintainer's GitHub account uses MFA or a passkey and has verified release-notification delivery.
- A verified encrypted backup and a previous signed installer available for rollback rehearsal.
- For Packaged Browser Runtime `v0.53.0-alpha.1` and later, migration `20260814_0023` and the cleanup journal must be available before any Gemini media transfer. A running or unresolved obligation in the current database blocks database restore; do not bypass it by replacing the database manually.

## Solo-maintainer signing-secret setup

The current workflow reads repository-level Actions secrets directly. In GitHub, open **Settings > Secrets and variables > Actions > Repository secrets**, then add these two secrets separately:

1. `WIN_CSC_LINK`: the base64 encoding of an exportable Authenticode `.pfx`/`.p12` certificate. It is not a username, account password, certificate purchase link, or ordinary web URL.
2. `WIN_CSC_KEY_PASSWORD`: the password chosen when that certificate was exported.

If GDS-G does not yet own an exportable Windows code-signing certificate, leave both secrets absent and do not dispatch the release workflow. A self-signed certificate is suitable only for isolated development and does not satisfy publication evidence. When a production `.pfx` exists, copy its base64 value directly to the clipboard without writing or printing it:

```powershell
$certificatePath = 'C:\protected\GDS-G-code-signing.pfx'
[Convert]::ToBase64String([IO.File]::ReadAllBytes($certificatePath)) | Set-Clipboard
```

Paste the clipboard into the `WIN_CSC_LINK` value field, add the secret, then clear the clipboard with `Set-Clipboard -Value ''`. Add `WIN_CSC_KEY_PASSWORD` in a second GitHub secret dialog. Never commit the certificate, encoded value, or export password. If the certificate is hardware-backed or provided through Azure Trusted Signing, update and validate the signing workflow for that provider instead of attempting to export it.

Repository secrets are appropriate for the current solo-maintainer workflow because releases are manual and the release job fails closed without signing. If maintainers are added later, move the two values to a `production-release` environment, make the job reference that environment, restrict release tags, and add a required reviewer who is not the person initiating the release.

## Account-backed integration validation

Credentials are never accepted through chat, issues, pull requests, source files, documentation, fixtures, logs, or diagnostics. Any credential disclosed through one of those channels is considered compromised and is not eligible for validation evidence.

- Portal sign-in is performed directly by the account owner in the isolated browser profile. Job Apply Pro may reuse the resulting encrypted browser session, but it does not read, record, export, or auto-fill the password itself.
- MFA, email security codes, CAPTCHAs, legal attestations, and signatures are supervised user-intervention boundaries. The workflow pauses, observes a fresh page after the user completes the challenge, and resumes only when the expected portal state is verified.
- Mail and calendar providers use OAuth with PKCE and least-privilege scopes. Raw mailbox passwords are never integration credentials.
- The application does not automatically create portal accounts. Account creation and acceptance of provider terms remain direct user actions.
- A live catalog entry remains `production_enabled=false` until the specific account, allowed actions, provider terms, test window, owner, and stop conditions are recorded and approved. Owning an account is not by itself permission to automate the provider.
- Final application submission, outbound mail, and calendar mutations retain their existing explicit-review, fingerprint, idempotency, and confirmation requirements.

## Standard package validation for signed-release preparation

Run from the repository root:

```powershell
pnpm install --frozen-lockfile
python -m pip install -e ".\backend[dev]"
pnpm format:check
pnpm lint
pnpm typecheck
pnpm test
pnpm build
pnpm package:backend
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test_packaged_backend.ps1
$env:CSC_IDENTITY_AUTO_DISCOVERY = "false"
pnpm --filter @job-apply-pro/desktop package:dir
pnpm --filter @job-apply-pro/desktop package:win
```

Install the unsigned candidate only on an isolated test workstation. Verify first-start migration, restart, backup create/verify/stage/apply, diagnostics export/redaction, update UI, Edge browser launch, sleep/resume, and uninstall with retained user data. Confirm native notifications begin disabled, enabling persists across restart, generic alerts appear in Windows Notification Center without protected source text, click activation opens the fixed workbench destination, Focus Assist behaves as expected, disabling stops future native delivery, and in-app alerts remain visible. Execute failure injections for no network, backend termination, invalid token, missing staged file, changed restore fingerprint, corrupt backup, database lock, unavailable browser runtime, unsupported notification delivery, and sleep/resume while an action is pending.

Do not reuse v0.61 counts, hashes or packaged-smoke results as v0.62 acceptance. Record the fresh `pnpm test` and `pnpm build` summaries, the backend collection total from `python -m pytest backend/tests --collect-only -q`, and the default desktop total separately from the opt-in delivered-supervisor and recovery-controller runs. The focused restore/calendar review may be repeated with:

```powershell
python -m pytest backend/tests/test_calendar_attempt_admission.py backend/tests/test_calendar_mutation_claims.py backend/tests/test_calendar_provider_admission.py backend/tests/test_calendar_oauth_pinning.py backend/tests/test_calendar_claim_migration.py backend/tests/test_forward_restore_history.py backend/tests/test_restore_history_inspection.py backend/tests/test_version_sync.py
pnpm --filter @job-apply-pro/desktop test src/main/calendar-event-ipc.test.ts src/renderer/src/CalendarEventPanel.test.tsx src/main/restore-recovery-controller.test.ts
```

Focused success does not replace the full commands above. After `pnpm package:backend`, run `scripts/test_packaged_backend.ps1` once against backend-dist and again against the backend copied into the unpacked app. Run the opt-in supervisor test against that exact delivered executable:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test_packaged_backend.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test_packaged_backend.ps1 -BackendDirectory release/win-unpacked/resources/backend
$env:JAP_LIFECYCLE_TEST_BACKEND = (Resolve-Path -LiteralPath 'release/win-unpacked/resources/backend/job-apply-pro-backend.exe').Path
pnpm --filter @job-apply-pro/desktop test src/main/backend-supervisor.packaged.test.ts
Remove-Item Env:JAP_LIFECYCLE_TEST_BACKEND
$env:JAP_RECOVERY_TEST_BACKEND = (Resolve-Path -LiteralPath 'release/win-unpacked/resources/backend/job-apply-pro-backend.exe').Path
pnpm --filter @job-apply-pro/desktop test src/main/restore-recovery-controller.packaged.test.ts
Remove-Item Env:JAP_RECOVERY_TEST_BACKEND
```

Record the exact commit, tool versions, command summaries, artifact sizes/hashes and Authenticode state in the production-readiness audit; no count or result is implied until those commands finish successfully.

### Calendar attempt acceptance

For `Calendar Attempt Admission v0.62.0-alpha.1`, prove that plan creation and execute are unavailable without the exact connected calendar provider, stable account identity, credential epoch, write permission and provider-specific write scope. Reviewable plans must be CREATE-only and primary-calendar-only, with invitation/reminder policies `NONE`, visibility `PRIVATE`, availability `BUSY`, attendees empty, and no recurrence, conferencing, caller-selected identifiers or unknown fields. A supplied workflow must identify an existing application. Reconnection, account/label/scope/adapter changes and ciphertext/fingerprint drift require a new plan before any claim or token access.

Exercise migration `20260913_0028`, including exact physical primary/unique/foreign-key shape, deterministic oldest matching legacy-attempt backfill, malformed relationship refusal, repeatable upgrade and fail-closed downgrade whenever any calendar plan exists. Under concurrent database sessions, exactly one `PLANNED` audit plus claim may win per plan. Exact plan/key/actor replay must return the same audit; a different key, conflicting key reuse or claim/audit/plan mismatch must not dispatch. Inject a crash after claim and a lost terminal write after provider entry: both attempts stay consumed and never redispatch automatically. Terminalization must be a one-way compare-and-set from the exact claimed `PLANNED` relationship.

For both Google and Microsoft fixtures, inspect the one POST body, fixed HTTPS target, disabled redirects/auth challenge replay, bounded identity-encoded response, deterministic provider-native duplicate-defense value and exact privacy/availability/reminder fields. Graph `dateTime` must be local wall time without an offset while its separate `timeZone` retains the reviewed IANA zone; its transaction ID must be a UUID. Invalid payload/token and clean provider rejection may be `FAILED` only through the typed definitely-not-applied path. Timeout, redirect, transport error, compression, oversize/slow/malformed response, unexpected status, invalid identifier and unexpected exception must be `UNCERTAIN`; no raw response, token, account identity or local idempotency key may appear in UI, audits or errors. `CONFIRMED` means provider acceptance and a validated identifier, not delivery or readback.

Exercise the native desktop flow with calendar-write capability absent/stale and present. Main owns the actor and idempotency key, refetches the exact plan, and shows provider, account, primary target, title, start/end, time zone, location and no-invitation wording. Cancel is the default and must be byte/network inert. A stale refetch, changed capability, duplicate click, concurrent IPC, renderer reconnect and `PLANNED`/`FAILED`/`UNCERTAIN` replay cannot create another attempt. UPDATE, attendee invitations and unattended/background scheduling remain disabled.

Restore qualification must use the schema-0028 44-table compiled policy. Backups before a calendar claim must be rejected after an attempt; a candidate that preserves the exact claim, oldest matching audit, plan/provider/kind/fingerprint and authenticated plan payload may proceed. Run these staged and final serialized-history cases without weakening v0.61 restore rollback controls. Mocked provider acceptance is not authorized live-provider evidence.

### Persistent portal profile acceptance

The historical `Origin-Bound Portal Profiles v0.73.0-alpha.1` baseline requires the complete normalized origin set before directory allocation and worker startup. After stopping it, reuse is allowed only with the same engine, exact stored spelling and identical origin set. An active case alias, differently cased stopped alias, another Workday/Taleo tenant origin, added/removed origin, or conflicting history must fail before worker entry. A different path on the same origin remains allowed. The desktop groups profile history case-insensitively per engine, marks inconsistent history non-reusable, lists at most 12 recent records, and offers only consistent non-Greenhouse Edge profiles. It displays no credential/cookie/token value and never calls a profile authenticated. Exact source checkpoint `f2bc3604b4a60df4905b16a58df18e281211c075` and candidate checkpoint `584263c5e4bb9c9633d314e53fcb72a591daf3ee` pass their local gates. This historical evidence does not transfer to v0.74 or satisfy protected, signed, physical, or authorized live acceptance.

### Reviewed profile retirement acceptance

The current source milestone is `Reviewed Portal Profile Retirement v0.74.0-alpha.1`. Create and stop a synthetic profile, verify inventory reports `AVAILABLE`, and request retirement. The first native choice must be Cancel. Confirm cancel performs no approval and preserves the directory. Preview must expose only engine/name/origins, retained-session count, entry counts, total bytes, fingerprint, and safety notice—not paths, filenames, or contents. Inject active state, case alias, conflicting origins, missing storage, root/nested reparse points, unsupported entries, stale session/inventory evidence, concurrent create/restart/resume/stop, rename failure, changed quarantine, and cleanup failure. Every pre-isolation failure must preserve the canonical profile. A post-isolation cleanup failure must keep the canonical name absent and reuse blocked. Successful approval must remove only the generated quarantine, retain every session/effect/checkpoint record, report `RETIRED`, and reject historical-name reuse. Exact source checkpoint `3aa119fb89f1ba241accea44b0d48183eb726916` passes 1,901 backend tests at 86.69% coverage across 17,370 statements and 508 default desktop tests with two explicit packaged-runtime opt-ins skipped. Ruff lint/format passes 242 files, strict mypy passes 210 files, all workspace checks and the production Electron build pass, and both dependency audits report no known vulnerabilities. Candidate checkpoint `3b1db2479cce4b928df9d49c4072da29bafa0c91` passes both package smokes and the delivered supervisor/recovery protocols. Its unsigned installer is 189,209,443 bytes with SHA-256 `63649F6B2928C50D7189990BE414F9D9EC068035A5D483EA9D98A04B66AE7424`; all executable artifacts report `NotSigned`. This local unsigned package evidence does not satisfy protected, signed, physical, or authorized live acceptance, and v0.73 results do not transfer.

### Reviewed profile quarantine recovery acceptance

The current source milestone is `Reviewed Profile Quarantine Recovery v0.75.0-alpha.1`. Inject a recursive-removal failure during v0.75 retirement and restart the application. The saved profile must report `CLEANUP_PENDING` only when the canonical profile directory is absent and exactly one ordinary `.retiring-<exact-profile-name>-<uuid>` directory agrees with exact stopped durable history. Preview must expose only engine, profile name, origins, retained-session count, opaque cleanup UUID, entry counts, remaining bytes, fingerprint, and safety notice—not a path, filename inventory, cookie, token, credential, or content. The first native choice must be Cancel and must leave the quarantine byte-inert.

Inject a malformed/wrong UUID, route/body mismatch, active session, case alias, conflicting origins/history, restored canonical directory, duplicate quarantine, unsafe engine/quarantine, nested reparse point, unsupported entry, stale session/inventory evidence, concurrent lifecycle request, repeated cleanup failure, and externally removed quarantine. Every case must fail closed or report completion only when the exact isolated directory is actually absent. Successful approval removes only that one derived quarantine, retains every durable session/effect/checkpoint record, keeps the historical name retired, and reports no provider logout or secure-erasure claim. Anonymous v0.74 `.retiring-<uuid>` data stays manual support because its profile association cannot be reconstructed safely. Exact source checkpoint `18cc87691558bfe0509a5c0d48e1791b7ba99783` passes 1,903 backend tests at 86.67% coverage across 17,493 statements and 512 desktop tests with two packaged-runtime opt-ins skipped. All static/build gates and both dependency audits pass. Candidate checkpoint `783c6662071b5a8001d3e27f6b491362aaabb19b` passes both package smokes and the 2/2 delivered supervisor/recovery protocols. Its unsigned installer is 189,218,090 bytes with SHA-256 `5CA7229E08B86D7DAB81ED96FB8D246CAED94F72AA5AD739DAEB5E14F799887A`; all executable artifacts report `NotSigned`. No v0.74 result transfers.

### Durable media and restore recovery acceptance

The historical source milestone `Interrupted Forward Restore Resume v0.72.0-alpha.1` remains the recovery protocol baseline. ADR-0082 extends only the already admitted v2 recovery protocol. At every interruption boundary, authenticate the complete prepared intent, every encrypted before/after object, current guard, current target state and any decision/receipt before the first recovery write. An initially `INTERRUPTED` operation must expose distinct rollback and resume fingerprints; `ROLLING_BACK` and `RESUMING` must expose only the already published direction. Cancel must keep the workspace blocked. Resume must publish `action=RESUME` first, skip exact `AFTER` targets, install only sealed after-images in original order with the database last, write an exact `APPLIED` receipt, reverify every target and clear the guard. Delete or change the staging directory and archive before resume to prove they are not read. Inject unknown target bytes, corrupt objects/records, stale/wrong fingerprints, legacy v1, direction switching, concurrent recovery, unexpected stdout/stderr, timeout, child failure, interrupted receipt/finalization and guard mismatch; all must fail closed or idempotently continue only the same authenticated direction. No SQLite or normal service import is allowed in the recovery-only CLI path.

The source baseline for this release is commit `496d9c9b3d80579c47484923013ab48625267934`: 1,895 backend tests pass at 86.64% coverage across 17,176 statements; 502 default desktop tests pass with two explicit packaged-runtime opt-ins skipped; Ruff checks 241 files and strict mypy checks 209 files. Prettier, oxlint, TypeScript, contracts, the production Electron build and both dependency audits pass under Node 24.19.0, pnpm 11.19.0 and Python 3.12.14. Candidate checkpoint `42bdc02544e67220e38c1590cc8092833adcfec0` also passes backend-dist and final delivered-runtime smoke plus the opt-in supervisor and native recovery protocols. Its unsigned installer SHA-256 is `E7162435FE0DF24D765282BF80F83A852F8E154EE2EAD37BF7DC5DDB1233814F`. Do not substitute this local unsigned package evidence for the still-required signed, physical-interruption, protected-CI or authorized live-integration evidence.

The historical `Reviewed Browser Field Reconciliation v0.71.0-alpha.1` contract remains in force. ADR-0081 permits closure of only a newly prepared uncertain reviewed field write. Before dispatch, verify that the runtime creates an encrypted reconciliation intent for the exact operation, attempt, request fingerprint, source page fingerprint, supported field action and deterministic verification. Lose the worker response after a real write, then require `USER_TAKEOVER`, the unchanged origin/page fingerprint, a matching latest uncertain attempt, two read-only postcondition proofs, the exact review fingerprint and fixed approval phrase. The Electron warning must contain no expected value and must default and cancel to Cancel. Approval must persist observation/checkpoint evidence before terminal reconciliation, perform zero browser mutation, keep original operation/attempt status `UNCERTAIN`, leave the browser in takeover and remove only the reconciled effect from unresolved attention. Inject a changed/moved page, mismatching value, unsupported verification or action, old effect without intent, corrupt ciphertext, stale fingerprint, replaced attempt, unavailable worker, malformed observation, concurrent approval and evidence/ledger failure; all must remain unresolved without replay. Exercise authenticated API route/body identity, strict IPC UUIDs, renderer eligibility, restore authentication/semantics, migration keys/uniqueness and real Chromium read-only behavior. Schema `20260915_0030` must protect 47 tables, and destructive downgrade must refuse retained reconciliation history.

ADR-0080's controlled-listbox field boundary and ADR-0079's identifier-backed final-submit boundary remain unchanged and separate. Supervised execution, final submission and `GREENHOUSE` allowlisting remain disabled by default. Exact backend-dist/delivered-package smokes and supervisor/recovery protocols must be rerun for the v0.71 commit; older package evidence does not transfer. It remains alpha until protected CI/security, authorized live Greenhouse acceptance, signing and physical installed Windows results are attached; package qualification is not release acceptance. ADR-0073 continues to require durable `PREPARED` and `DISPATCHING` ownership before browser and AI provider calls, immutable original terminal outcomes, no fallback after ambiguity, startup recovery to `UNCERTAIN` and safe static errors. ADR-0062 through ADR-0071 recovery, media, lifecycle and restore controls remain mandatory. No field reconciliation establishes provider delivery, authorizes a submit/navigation/upload/click retry, resumes automation, or transfers evidence to another action family.

For v2 preparation, verify complete reviewed staged-source authentication precedes any staged SQLite query. Require the compiled 44-table schema-0028 physical history and dependency checks against one exact original byte snapshot. Verify the candidate database is deserialized only into an exact-schema `:memory:` connection, the default-deny authorizer permits only required direct bookkeeping inserts/named-column updates, and mail/calendar attempts plus broad history preservation are rechecked on the serialized result. Exercise denied schema, function, pragma, delete, trigger/view, recursive-source and unrelated-table mutation. At the maximum supported inventory, prove staged inputs are stream-checked before allocation, database/document plaintext is sealed one item at a time, the database is last, 4 MiB control-record, 512 MiB-plus-envelope object, per-side 1 GiB and 256 MiB per-file limits fail closed, and operation/global retained-evidence count/byte quotas are rechecked for each publication before guard activation or live writes. Inject every pre-guard preparation/publication failure and require deletion of only the exact newly allocated unactivated operation when safe inventory can be proved; uncertain residue must remain retained and count against later admission.

The package verifier must independently authenticate exact v2 record/source shape, operation/workspace binding, reviewed-to-applied plan identity, target order, unique deterministic object names, every referenced before/after object, original database and document preimages, receipt digest/inventory and every live applied target. It must reject an active guard, rollback decision, extra operation file, missing/extra/unreferenced object, changed live byte, wrong key/context, reparse point, hard link, oversize record/object and unexpected plaintext output. A successful forward-apply verifier run does not exercise the recovery controller. The `JAP_RECOVERY_TEST_BACKEND` opt-in closes the source-controller-to-delivered-backend command/protocol gap with synthetic data, but it mocks Electron key decryption/dialogs and is not the physical installed-app rehearsal below.

Exercise that controller separately from the packaged application with synthetic v2 evidence and the real `safeStorage` key location. Confirm a guarded launch ignores packaged project/database environment overrides, constructs no normal services, and uses only the hidden redirected console backend. Cancel must be the default for both interrupted rollback and terminal finalization and must leave the guard unchanged. Exact rollback/finalization must re-inspect the terminal state, require the guard to clear, close the app and allow normal startup only on the next launch. Missing/corrupt protected key, legacy v1 evidence, failed initial inspection, stale fingerprint and changed targets must leave the workspace blocked. If stderr, unexpected/oversized output, timeout, command failure or failed post-inspection occurs after an authorized mutating command, require the current process to close without normal startup and preserve all evidence; do not claim the guard remains, because the backend may already have completed a verified terminal transition before the controller lost trustworthy observation.

Use synthetic files and mocked provider responses first. Verify an intent is committed before transfer, validated identifiers are encrypted, known resources survive a backend interruption and receive only deletion requests after lease expiry, and unknown finalization becomes manual review without listing or reuploading files. Check same-credential admission across provider aliases, current-owner lease renewal, stale-owner rejection, changed/removed credentials, unreadable ciphertext, a locked database, and more than 100 mismatched-credential records followed by a matching identity. Different API keys cannot be assumed to identify different remote accounts; original-credential matching is deliberately conservative. Current leases are renewed for 20 minutes before lifecycle phases; recovery makes at most two deletion attempts per cycle, waits 60 seconds between cycles, uses a 15-second network timeout, and schedules failed deletion retries exponentially from 60 seconds up to 3,600 seconds. These are ownership and scheduling controls, not hard real-time end-to-end deadlines.

Verify the Operations/recovery panel exposes only safe status metadata; its retry action must not upload, invoke a model, or replay a failed request. Unknown-resource acknowledgment requires the exact phrase `I VERIFIED PROVIDER MEDIA CLEANUP` and the current record timestamp. Do not acknowledge without independent provider review; local acknowledgment is not programmatically confirmed remote deletion. Known resources with unreadable ciphertext must remain preserved and cannot be acknowledged through this unknown-only action.

Verify **External effects requiring attention** reports aggregate unresolved counts and no more than the 20 newest unresolved `PREPARED`, `DISPATCHING`, or `UNCERTAIN` records. Confirm the response and renderer omit prompts, candidate data, page/provider content, request/claim fingerprints, actors, credentials, tokens, native keys, expected field values, encrypted intent, raw confirmation identifiers and raw errors. Confirm there is no generic retry, clear, or resolve control. The only supported closure paths are the exact reviewed Greenhouse field, navigation, upload and final-submission contracts in ADR-0081 and ADR-0086 through ADR-0088; every other future reconciliation action requires its own evidence contract and acceptance cases before it can change the unresolved projection.

For database-restore tests, stop the API and recovery worker through the supervisor and wait for process exit. Require closed original and staged databases: any WAL, SHM or hot-journal sidecar blocks restore before SQLite reads; do not delete sidecars to force admission. Prove that complete plan/manifest/archive/staged-input authentication finishes before the staged SQLite file is queried. On closed storage, confirm admission rejects unresolved media obligations in either snapshot; missing/corrupt/inaccessible data; unsupported or physically altered schema, indexes, uniqueness or foreign keys; triggers/views/virtual or unknown tables; duplicate/malformed/broken relationships; unauthenticated encrypted fields; changed current rows, exact-set authority/session/cache state, or immutable document evidence. A valid older database remains compatible only when it preserves the complete compiled schema-0027 dependency graph. Preserve the current database, restore-control evidence and original key under the protected backup policy; never disable the guard or launch an older binary to bypass it. Authorized live Gemini validation additionally requires owner configuration, reviewed terms/privacy/retention settings, explicit external-AI and media consent, and sanitized outcome evidence. Provider auto-expiry is not proof of immediate deletion.

ADR-0067 acceptance requires deterministic PROCESSING-to-ACTIVE/FAILED cases, exact original resource/MIME/URI validation, a shared maximum of 30 processing GETs, one invocation-local work budget across every image and the response, and post-response-construction expiry rejection. Verify the separate 30-second cleanup allowance still traverses every durable obligation and that unresolved retention is terminal. A mocked successful deletion is not live retention evidence, and HTTPX phase/inactivity timeouts do not establish hard OS or gateway-wide cancellation.

ADR-0068 acceptance requires fixed public GET fixtures, exact source/profile binding, immutable concurrent import, stale/changed/unavailable source handling and rejected fabricated transitions. In both packaged copies, verify invalid board/posting input and a missing local import profile fail before public transport. These negative probes prove frozen routing/admission, not live Greenhouse compatibility. A recognized URL, imported posting or mock score is not permission to apply.

Forward database restore preserves current rows and their dependency closure across 47 explicit schema-0030 tables, authenticates encrypted payloads and immutable documents, validates calendar-claim, external-effect and reconciliation relationships, and requires exact equality for mutable OAuth, provider-sync/calendar, browser/portal/challenge, configuration and AI-cache state that a restored-only snapshot could otherwise revive. The exact original byte snapshot is checked against the authenticated staged candidate before bookkeeping and against the final serialized bytes afterward; every live target is checked against its sealed `BEFORE` image immediately before guard activation. Run the dedicated backup-before-mutation, schema, relational, quota and document cases for the exact candidate. Do not present this as proof of an external action that was never durably recorded: unsupported provider/browser/model operations still need separately reviewed intent/readback contracts. V2 interrupted recovery can restore only the active operation's authenticated exact preimages or finish only its already admitted exact after-images; it cannot merge later activity or make an unsafe forward restore admissible.

## Signed publication

1. Once signing and acceptance prerequisites above are satisfied, tag the exact approved commit using the version in `VERSION` and push that tag, or dispatch **Signed Windows Release** for that ref. A private-alpha qualification does not authorize tagging or publishing a signed production candidate.
2. The workflow tests, builds, requires the certificate, signs the NSIS installer, generates an SPDX JSON SBOM, verifies Authenticode, creates SHA-256 checksums and dependency inventories, and only then publishes a prerelease.
3. Download the published installer on a clean supported Windows workstation. Verify `Get-AuthenticodeSignature` reports `Valid`, the subject is the expected publisher, and the SHA-256 value matches `SHA256SUMS.txt`.
4. Install, launch, perform the smoke workflow, and confirm the update metadata resolves to the same signed artifact.
5. Promote only after support ownership and known-issue notes are published. Do not describe mock-only or replay-only integrations as production-tested.

## Interrupted restore admission

For ADR-0066/ADR-0071/ADR-0082 restores, preserve the whole workspace and original master key before any recovery action. `restore-control/active.guard` blocks normal startup, migration and updates. A v2 `restore-control/operations/<uuid>/` contains authenticated encrypted intent, every target's before/after object, an optional single-direction `ROLLBACK` or `RESUME` decision and a receipt only after a terminal state was verified. The database before-image exists even for document-only restore because restore bookkeeping changes the database. Legacy v1 directories may contain only intent, a database preimage and optional completion receipt; they do not authorize document rollback or forward resume. Older `.pre-restore` files are neither overwritten nor assumed authoritative.

For an installed package, reopen the same version. The active guard must route startup into the native recovery-only controller before key creation, migration, API services, renderer windows or update checks. The controller decrypts the existing OS-protected key, runs bounded authenticated inspection through the bundled console backend, and presents only fixed native choices. **Keep workspace blocked** is both the default and cancel action. Do not export or paste the protected key into a terminal.

Choose **Roll back exact restore** only after confirming that returning every operation target to its exact original state is intended. Choose **Resume exact restore** only after confirming that the originally reviewed and already admitted restore should finish. The controller passes only the selected action's unchanged inspection fingerprint. The durable decision is written before recovery targets and cannot change direction; interrupted retries skip targets already at the chosen state and keep the database last. Rollback may remove only a known introduced file still at its exact after-image. Resume uses only retained encrypted after-images and never rereads staging, archive, or restored SQLite data. Unknown live bytes, missing/corrupt images, links, sidecars, a stale fingerprint, contradictory receipt/decision, wrong key or cleared/different guard remain blocked. Neither action merges history.

Choose **Finalize exact restore state** only for an authenticated terminal `APPLIED` or `ROLLED_BACK` receipt whose complete target inventory matches live bytes. The native controller re-runs inspection after either action and requires the expected terminal state and a cleared guard, then closes the application; reopen it to start normally. Legacy v1 incomplete replacement remains manual recovery. Do not fabricate receipts or fingerprints, remove guards/sidecars, force stale ownership, generate a replacement key or launch an older version that ignores admission.

`restore-status`, `restore-inspect`, `restore-rollback`, `restore-resume` and `restore-finalize` remain strict backend protocol commands for controlled source/package testing and qualified manual recovery. They do not replace the installed native key mediation and must not be used to solicit or expose a user's protected key.

Before release, exercise database-only, document-only and combined restore in a supported local workspace. Verify hot journals are preserved even when the plan ID is invalid; missing databases do not become empty files; a staged WAL cannot supply history that would be absent from the replacement; and an interrupted operation remains blocked after a new desktop process starts. At every target-install boundary, inspect then roll back and prove exact original database/documents, database-last ordering, introduced-file removal limits and retry convergence. Successful packaged smoke must authenticate v2 intent/receipt, every referenced before/after object, the original database image, exact live terminal targets, absence of an active guard/decision after apply and exact retained draft/readiness state. V0.59's unconfigured packaged probe proves offline previews remain unsendable with zero audits after restore; actual accepted/uncertain send-history preservation is source-tested and still needs authorized packaged acceptance.

## Rollback

1. Stop Job Apply Pro and copy `%APPDATA%\Job Apply Pro` to protected recovery storage.
2. If the failure followed a data restore, preserve the database, any legacy `.pre-restore` copy, the complete `restore-control` directory, staged files and encrypted backups. If admission is blocked, stop this rollback drill and follow the interrupted-restore section; an older binary must not bypass the guard.
   Preserve the current encrypted media journal, every mail-send audit/claim and the original key. Resolve known-resource recovery or independently verified unknown-resource review through the current compatible version before any database replacement; a backup made before an upload cannot cancel the resulting provider obligation. An older snapshot must not erase a recorded mail attempt.
3. Uninstall the faulty application. User data is retained by installer policy.
4. Install the prior signed version and verify its publisher and checksum.
5. Start it offline only after confirming that it understands the current admission and external-effect history safeguards. If its schema cannot open the newer database, stop it and prepare a compatible recovery plan; never force an unsupported schema downgrade or use an old restore implementation to bypass current history checks.
6. Confirm health, record counts, encryption access, and attempted-versus-confirmed evidence before reconnecting integrations.
7. Disable or withdraw the faulty release, document the affected versions and detection window, retain diagnostics, and open the incident procedure.

Rollback is verified only when the previous signed installer and a compatible verified backup have completed this drill on a real Windows workstation. Source compatibility tests alone are not a rollback drill.
