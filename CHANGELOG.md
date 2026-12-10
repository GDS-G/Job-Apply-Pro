# Changelog

All notable changes follow Keep a Changelog conventions and Semantic Versioning.

## [0.85.0-alpha.1] - Unreleased

### Integrated Windows Private Alpha

- Give the complete integrated local workflow source one build name and synchronized release identity; schema remains `20261108_0040`.
- Package a private Windows alpha with a separate application/workspace identity and no update feed for isolated side-by-side evaluation.
- Align installation guidance, requirements traceability, architecture decisions, and release acceptance with the integrated implementation.
- Keep source, delivered-package, installed-Windows, signed-release, and live-provider results separate. Record current validation in the readiness audit rather than transferring older passes.
- Keep browser capabilities, field execution, and submission disabled by default; a private-alpha package does not enable provider automation.
- Fix browser packaging to stage one current full Chromium revision and qualify the explicit built/delivered browser bundle. Preserve optional SSL rejection-policy data required by the build Python's frozen standard library.
- Fix local desktop navigation and private-alpha update status found during installed evaluation, then rebuild the current unsigned installer from runtime commit `50f6af5642d2dca84ca68580750bbb61b009d8e2`.
- Record 3,359 backend tests passed at 88.57% combined coverage, 1,101 default desktop tests passed plus two intentional package-only skips, both backend smoke copies passed, and both delivered-runtime protocols passed. Installed local evaluation covers a synthetic profile/resume, native file selection, key protection, backup staging and database/protected-key preservation across uninstall/reinstall. Ordinary installed startup/restart and synthetic-profile persistence pass through Windows Explorer; reopening the separate resume/backup fixture after reinstall was not run. See the [qualification record](docs/architecture/2026-12-10-private-alpha-qualification.md) for exact scope.

## [0.84.0-alpha.1] - Source checkpoint

### Integrated local workflows

- Preserve the complete November integration in implementation commit `dcad2a2675973fc63cbe01869f0dae31573a90a3` and documentation checkpoint `872d4c57fbae0fa3b638662a1ac7756332dea621`.
- Add reviewed LinkedIn structured postings, immutable local saving and readiness, candidate selection, and source-bound imports for the seven configured boards.
- Add candidate search policies, reviewed saved-search capture, recurring read-only discovery, and explicit local preparation receipts that still require full-posting review.
- Add exact employer handoff, bounded application authority, reviewed native fields/resume upload/Next continuation, separately reviewed final submission, and durable receipts.
- Add app-open scheduled continuation of already approved applications, next-start runtime capability settings, and authenticated restore preservation through schema `20261108_0040`.
- Add bundled-browser provisioning and dependency-security maintenance. The November 9 source audit passed 3,359 backend and 1,089 desktop tests; those historical results are not v0.85 package acceptance.

## [0.82.0-alpha.1] - Unreleased

### Reviewed LinkedIn Job Identity

- Record a bounded list of visible H1-H3 headings in browser observations and bind it into the existing page fingerprint.
- Add a read-only LinkedIn identity review that accepts only the exact captured takeover session, allowed origin, `JOB_DETAIL`/`JOB_EXTRACTION` match, canonical `/jobs/view/<id>` HTTPS URL, and one visible bounded H1.
- Reject query strings, fragments, embedded credentials, nondefault ports, alternate paths, zero-prefixed or missing IDs, stale observations, ambiguous headings, and non-LinkedIn authority.
- Return only the canonical source URL, provider job ID, normalized title, evidence identifiers, timestamp, and a deterministic review fingerprint; persist or import nothing.
- Add authenticated GET API, typed backend client, UUID-validating sandboxed IPC/preload bridge, and an exact-run/fingerprint renderer review card.
- Add service, API, real Chromium, client, IPC, and renderer regressions while retaining schema `20260915_0030` and default-disabled production portals.
- Treat controlled fixtures as contract evidence only; authorized LinkedIn legal/terms approval, live validation, signing, and physical Windows qualification remain separate gates.

## [0.81.0-alpha.1] - Unreleased

### Reviewed Greenhouse Contenteditable Single-Select

- Extend the reviewed Greenhouse single-select contract to a `div` or `span` only when the live DOM reports `isContentEditable` and all existing expanded, single-owned-visible-listbox invariants hold.
- Record explicit contenteditable metadata in backend observations and the shared desktop contract without exposing entered values.
- Give ARIA-labelledby custom comboboxes an exact role-and-accessible-name locator instead of generic label targeting.
- Recheck tag, live editability, role, popup, expansion, listbox ownership, visibility, enabled state, multiselect state, and exact unique option label immediately before one scoped click.
- Verify contenteditable selection by normalized element text while preserving native input-value verification for input comboboxes.
- Advance the Greenhouse form policy identifier to `greenhouse-form-execution-contract/2` so v0.81 reviews cannot be confused with the narrower historical contract.
- Add domain, contract, coverage, execution, and real Chromium positive/stale-state tests; changed noneditable controls fail closed and uncertain dispatches remain non-retryable.
- Reuse schema `20260915_0030`; live Greenhouse acceptance, protected integration, signing, and physical Windows validation remain separate gates.

## [0.80.0-alpha.1] - Unreleased

### Reviewed Browser Link Navigation

- Derive ordinary navigation candidates in the backend from one visible, enabled, uniquely keyed native anchor in a supervised non-Greenhouse takeover session.
- Strip query values, fragment values, embedded usernames, and embedded passwords from browser observations; retain only non-sensitive presence flags and reject those targets.
- Reject downloads, JavaScript/non-HTTP(S) links, already-current targets, foreign origins, cross-portal hosts, duplicates, stale pages, and changed reviews.
- Bind a backend review fingerprint to the policy, run/session/portal, allowed origins, exact source evidence, control identity/label, and exact normalized target URL.
- Require a Cancel-default native Electron review and fixed backend approval phrase; the renderer supplies no URL or claimed result.
- Reobserve after resume, reprove the immutable review, then issue one standard direct `NAVIGATE` with exact `URL_EQUALS` instead of clicking the DOM anchor.
- Reuse v0.79 no-replay exact-URL reconciliation when a worker response is uncertain; never retry the navigation.
- Reuse schema `20260915_0030`; production portals, authorized live acceptance, signing, and physical Windows validation remain separate gates.

## [0.79.0-alpha.1] - Unreleased

### Reviewed Browser Exact URL Reconciliation

- Add exact `URL_EQUALS` verification and use it for Reference ATS direct navigation instead of path-substring acceptance.
- Prepare encrypted reconciliation intent only for one standard allowlisted direct navigation whose explicit target differs from the current URL.
- Bind operation/attempt/request, `EXACT_URL` scope, exact source and target URLs/origins, source page type, source page fingerprint, and exact postcondition before dispatch.
- Require two fresh read-only observations of the exact target URL/origin, a changed page fingerprint, a bounded page type, and worker-maintained `previous_action = NAVIGATE`.
- Reject redirects, partial URLs, already-current targets, manual browsing, arbitrary link clicks, stale previews, missing worker provenance, and older actions without intent.
- Keep original operations/actions/attempts immutable `UNCERTAIN`, terminalize only reconciliation, retain user takeover, and perform no navigation or retry during proof.
- Add `GREENHOUSE_STAGE` versus `EXACT_URL` preview scope, shared-contract typing, generic Operations wording, and Cancel-default scope-specific native review.
- Authenticate the disjoint exact-URL payload during forward restore while preserving historical Greenhouse navigation intent; explicitly restore-authenticate v0.78 submission policy closure.
- Reuse schema `20260915_0030`; production portals, authorized live acceptance, signing, and physical Windows validation remain separate gates.

## [0.78.0-alpha.1] - Unreleased

### Reviewed Browser Submission Reconciliation

- Prepare encrypted reconciliation intent before dispatch only for the exact reviewed Greenhouse final-submit control.
- Bind operation/attempt/request, control/locator, source origin/page/review stage/form review, portal-adapter version, and identifier-backed confirmation postcondition.
- Require two fresh read-only observations of the same-origin Greenhouse confirmation stage, provider confirmation signal, changed page fingerprint, and bounded confirmation identifier.
- Keep the raw confirmation identifier out of the API, Electron bridge, renderer, and public effect record while binding a keyed identifier fingerprint into reviewed evidence.
- Reprove on approval, preserve the original `UNCERTAIN` operation and attempt, and terminalize only reconciliation without repeating a click or submission.
- Follow successful desktop reconciliation with the existing read-only supervised capture so the run becomes `SUBMISSION_CONFIRMED` only while the confirmed page remains current.
- Add authenticated API, typed client/preload contracts, strict IPC identifiers, a Cancel-default native warning, a submission-specific Operations control, and exact restore authentication.
- Reuse schema `20260915_0030`; production Greenhouse, authorized live acceptance, signing, and physical Windows validation remain separate gates.

## [0.77.0-alpha.1] - Unreleased

### Reviewed Browser Upload Reconciliation

- Prepare encrypted reconciliation intent before dispatch only for the exact reviewed Greenhouse selected-document upload.
- Bind operation/attempt/request, control/locator, source origin/page/stage/form review/upload status, and the exact staged filename, byte count and SHA-256.
- Redact every persisted upload path and clear the staged plaintext after the one attempt.
- Require two fresh read-only same-stage observations with a changed page fingerprint and exactly one expected filename occurrence.
- Reprove on approval, preserve the original `UNCERTAIN` operation and attempt, and terminalize only reconciliation without uploading again.
- Add authenticated API, typed client/preload contracts, strict IPC identifiers, a Cancel-default native warning and an upload-specific Operations control.
- Extend forward-restore authentication to exact field, navigation and upload reconciliation payloads while reusing schema `20260915_0030`.
- State explicitly that filename observation is local file-selection evidence, not proof of provider receipt, bytes, retention, parsing, application attachment or submission.

## [0.76.0-alpha.1] - Unreleased

### Reviewed Browser Navigation Reconciliation

- Prepare encrypted reconciliation intent before dispatch only for the exact reviewed Greenhouse one-stage navigation action.
- Bind intent to operation, attempt, request, control, locator, source origin, page type, stage, form review, and page fingerprint.
- Add a read-only proof that requires the same origin, a changed fingerprint, and a recognized strictly later non-confirmation Greenhouse form stage.
- Reprove on approval, preserve the original `UNCERTAIN` operation and attempt, and terminalize only the reconciliation record without replaying browser I/O.
- Add authenticated API, typed client/preload contracts, strict identifiers, a cancel-default native warning, and kind-specific Operations controls.
- Preserve field reconciliation separately and reject same-page, earlier/equal, confirmation, unknown, foreign-origin, stale-review, and generic-click outcomes.
- Reuse schema `20260915_0030` with restore validation for the new reconciliation kind; no migration is required.

## [0.75.0-alpha.1] - Unreleased

### Reviewed Profile Quarantine Recovery

- Name future failed-retirement quarantines with an exact profile identity plus an opaque UUID so they can be rediscovered after restart without exposing a path.
- Add `CLEANUP_PENDING` profile state and a sanitized pending-cleanup identifier while keeping active, retired, available, and inconsistent states distinct.
- Bind recovery preview to exact engine/name/origins, every durable session state and timestamp, the cleanup UUID, and a fresh bounded ordinary-file inventory.
- Require a cancel-default native Electron warning and fixed backend approval phrase before retrying isolated cleanup.
- Reject restored canonical storage, duplicate or aliased quarantine names, unsafe/reparse-backed entries, malformed identifiers, stale inventory, and route/body mismatch.
- Preserve all durable browser session, effect, and checkpoint evidence and keep the historical profile name unavailable after cleanup.
- Keep anonymous v0.74 quarantine recovery, provider logout/revocation, forensic secure erasure, automatic retention, and bulk cleanup out of scope.

## [0.74.0-alpha.1] - Unreleased

### Reviewed Portal Profile Retirement

- Inventory historical browser profiles as available, active, retired, or inconsistent without exposing local paths, cookie contents, tokens, or credentials.
- Add a backend-derived retirement preview whose fingerprint binds the exact engine/name/origins, durable sessions, and bounded local inventory metadata.
- Require a cancel-default native Electron confirmation and fixed backend approval phrase; the renderer cannot provide a path, fingerprint, inventory, or claimed result.
- Serialize browser profile creation and lifecycle transitions with retirement across request-scoped services.
- Reject active, case-aliased, conflicting, missing, reparse-point, unsupported, stale, or concurrently changed retirement targets before destructive cleanup.
- Atomically isolate the exact derived profile directory, reverify it, remove only that quarantine, retain all durable session evidence, and block silent reuse of a retired name.
- Keep provider logout/revocation, secure media erasure, retention policy, and administrative bulk cleanup out of scope.

## [0.73.0-alpha.1] - Unreleased

### Origin-Bound Portal Profiles

- Bind every engine/profile identity to one exact normalized origin set across all durable browser-session history before allocating another session or calling the browser worker.
- Treat Windows profile names case-insensitively while requiring the exact saved spelling, preventing differently cased aliases from sharing one profile directory.
- Reject active reuse, conflicting legacy histories, and origin-set changes with a fail-closed instruction to choose a new profile name; permit exact reuse on a different path of the same origin.
- Surface recent supervised portal profile names, engines, portal kinds, and exact origins from existing authenticated run/session responses without adding a credential store or schema migration.
- Offer only consistent non-Greenhouse Edge profiles in the generic supervised form and explain that another tenant/account requires another name.
- Keep sign-in, MFA, CAPTCHA, terms, legal attestations, signatures, and assessments as visible user actions; store no password, security code, token, cookie, or asserted login status.

## [0.72.0-alpha.1] - Unreleased

### Interrupted Forward Restore Resume

- Extend authenticated v2 recovery inspection with a distinct, fingerprint-bound forward-resume choice while keeping cancellation and workspace preservation as the native default.
- Publish one immutable `ROLLBACK` or `RESUME` decision before recovery writes; refuse direction changes across retries or relaunches.
- Resume only from the active operation's authenticated encrypted after-images, skip already completed targets, keep the database last, and avoid staging, archive, SQLite, and normal-service reads.
- Require every live target to be an exact sealed before/after state before mutation, an exact `APPLIED` receipt afterward, terminal reinspection, and a cleared guard before reporting success.
- Add the database-free `restore-resume` packaged-backend command and strict Electron protocol parsing for `INTERRUPTED`, `RESUMING`, `ROLLING_BACK`, `APPLIED`, and `ROLLED_BACK`.
- Preserve legacy v1 manual/completion-only behavior, the existing v2 rollback contract, schema `20260915_0030`, and all production signing, physical release-lab, and live-provider gates.

## [0.62.0-alpha.1] - Unreleased

### Calendar Attempt Admission

- Bind immutable CREATE-only calendar plans to the exact provider account, OAuth connection epoch, primary-calendar target, policy version and provider wire contract reviewed by the user.
- Freeze each create to private visibility, busy availability and no reminders/invitations; reject updates, attendees, conference creation, recurrence, caller-selected provider IDs, stale bindings and unsupported event fields before a claim or provider call.
- Atomically reserve one permanent attempt per plan before token resolution or transport; exact-key retries replay the claim while different keys and recovered `PLANNED` outcomes never redispatch.
- Derive provider-native Google event IDs and Microsoft Graph transaction IDs from the claimed attempt, while treating them as duplicate defenses rather than permission to retry ambiguity.
- Record only typed definitely-not-applied outcomes as `FAILED`; retain transport, timeout, malformed-response, unexpected and lost-terminal-write outcomes as consumed `UNCERTAIN` or `PLANNED` attempts for reconciliation.
- Add cancel-default native review that refetches the exact plan and displays provider, account, calendar target, event values, time zone and fixed private/busy/no-reminders/no-invitations policy before execute.
- Keep credential handles in Electron main while exposing only sanitized integration health to the renderer.
- Add migration `20260913_0028` and preserve exact claim → audit → plan relationships through the compiled forward-restore history policy.
- Qualify 1,774 backend tests, 479 default desktop tests, both frozen-backend package copies and the delivered supervisor/recovery protocols; retain protected, physical and live-provider validation as separate gates.
- Keep calendar UPDATE, unattended writes, provider delivery claims, live acceptance, signing and physical Windows validation outside this source milestone.

## [0.61.0-alpha.1] - Unreleased

### Durable Restore Rollback

- Seal authenticated before/after images for every document target and the bookkeeping database before publishing the v2 restore guard.
- Preserve the compiled schema-0027 recorded-history graph across application, portal/browser, OAuth, communication/calendar, AI/model/media and readiness data; authenticate staged bytes before SQLite inspection and recheck exact snapshot, final serialized bytes and live targets.
- Build restore bookkeeping in a default-deny, authorizer-confined in-memory database with exact physical schemas, install the database last, and require exact terminal receipts before finalization.
- Add authenticated inspection plus explicit fingerprint-bound rollback that resumes conservatively and removes only known operation-introduced files.
- Preserve legacy v1 completion/manual recovery while rejecting automatic rollback, forward apply resume, unknown target bytes and rollback after a cleared guard.
- Add strict database-free recovery CLI commands, package-evidence verification and adversarial publication, crash, concurrency, alias and corruption regressions.
- Qualify the exact backend-dist and installer payload plus real-process supervisor/recovery protocols; keep signing, protected integration and physical installed Windows recovery as separate release gates.

## [0.60.0-alpha.1] - Unreleased

### Reviewed Job Readiness

- Review exact saved Greenhouse source lines as mandatory, preferred or ambiguous requirements, with no generated employer claims.
- Link each finding to current locked application-permitted evidence; keep coverage separate from explicit eligibility approval.
- Require current source/evidence before immutable resume selection, with full metadata/byte/extraction fingerprints and encrypted append-only reviews.
- Commit approvals, legitimate workflow milestones and selection audits atomically; deny generic selection bypass and stale/concurrent approvals.
- Add migration 0027, strict IPC, cancel-default native review, stale-safe UI and adversarial regressions. No browser, provider, upload or submission action occurs.

## [0.59.0-alpha.1] - Unreleased

### Source-Bound Replies

- Distinguish explicit new messages from replies bound to verified synchronized source, stable provider identity and connection epoch.
- Preserve exact Gmail thread/header identity and use Outlook immutable source IDs with one reviewed reply request; reject ambiguous MIME routing.
- Encrypt source context, isolate accounts/reconnects and preserve legacy records without inventing authority.
- Recheck source/account/content around native approval and before one-attempt dispatch. Offline previews remain unsendable; no fallback or automatic retry.
- Add migration, wire, concurrency, provenance, IPC and UI regressions. Delivery reconciliation and live acceptance remain separate work.

## [0.58.0-alpha.1] - Unreleased

### Greenhouse Public Discovery

- Add explicit public-board listing, selected-posting review and profile-bound local import without candidate transmission or applications.
- Bound fixed-origin GETs, identifiers, JSON, source text, URLs and operation time; preserve immutable versioned source fingerprints.
- Atomically deduplicate local jobs/applications and reject stale, vanished or changed sources without overwriting history.
- Expose backend-derived controls and prohibit fabricated public transitions for real imports; qualification remains not evaluated.
- Add client, API, migration, transaction, IPC and renderer regressions. Real application flows and live acceptance remain separate work.

## [0.57.0-alpha.1] - Unreleased

### Gemini Processing Budget

- Share one monotonic work allowance across every upload, processing poll, interaction and response-validation phase in a Gemini invocation.
- Poll only the original registered resource, at most 30 GETs across all invocation files, with bounded waits and current journal ownership.
- Keep known-resource deletion under a separate 30-second cleanup allowance; still traverse every durable obligation when network time is exhausted.
- Preserve no-transfer intent abandonment, unknown-finalization manual review and terminal retention-error precedence. Expired work never returns success merely because response construction finished late.
- Add deterministic clock, streaming, metadata, lease and cleanup-boundary regressions. These are cooperative phase checks, not hard OS cancellation or live retention acceptance.

## [0.56.0-alpha.1] - Unreleased

### Durable Restore Admission

- Persist encrypted restore intent and a startup guard before candidate replacement; verify authenticated final-target receipts before clearing admission.
- Coordinate normal runtime and offline restore with OS-backed exclusive ownership, bounded file inventories and supported local-path checks.
- Refuse original or staged SQLite sidecars before restore reads; missing databases, linked files and redirected paths cannot trigger an implicit empty database or hot-journal recovery.
- Preserve a fresh encrypted database preimage, mail-send history and media-cleanup obligations; commit restore bookkeeping in one transaction.
- Block desktop startup and updates after an incomplete restore; never regenerate a missing key for an existing workspace. Add database-free status and evidence-only finalization commands.
- Retain explicit limits: no deterministic rollback, automatic resume, multi-file atomicity, arbitrary cloud/external layouts or physical power-loss guarantee.

## [0.55.0-alpha.1] - Unreleased

### Verified Mail Attachments

- Resolve encrypted candidate PDF/DOCX originals through owning workflows, bound file/container limits, and immutable ordered review manifests; recheck exact bytes before provider access.
- Deliver selected bytes as Gmail MIME or inline Outlook attachments using `Mail.Send`; distinguish provider acceptance, explicit failure and transport uncertainty without invented delivery evidence.
- Bind drafts and token refresh to the reviewed OAuth connection, reserve each draft atomically before sending, and preserve exact-key replay while rejecting a second attempt under a new key.
- Block database restore that would discard or change existing mail attempts or claims, including legacy, failed and uncertain outcomes; keep staged snapshots from reopening already attempted drafts.
- Add a native-confirmed mail review panel with strict IPC validation and no plaintext attachment bytes in the renderer.
- Separate proven pre-dispatch review failures from uncertain sends; permit another manual review only after an explicit successful refresh for the former.
- Exercise synthetic PDF/DOCX manifests, encrypted draft round-trip and disabled-provider send admission through the packaged API.
- Explicitly load backend strict mypy configuration in local/CI checks; earlier root runs did not load that configuration despite historical documentation describing them as strict.

## [0.54.0-alpha.1] - Unreleased

### Fixed

- Coalesce backend startup and shutdown, track migration/service/restore child ownership, and require observed exit before releasing ownership.
- Bound migration/readiness observation, cancel stale requests and backup scheduling, and prevent old processes or reentrant listeners from reviving automation.
- Keep non-atomic restore writers alive on observation timeout; block restart, quit or update while writing, and block automatic relaunch after an uncertain restore outcome.
- Await safe desktop shutdown and update preparation, acquire a single-instance lock before key initialization, and keep a visible recovery window if shutdown is unsafe.

### Added

- Deterministic process/timer, client cancellation, quit and update regression tests; explicit source versus physical-process limitations in ADR-0064.
- Corrected product traceability: named-portal end-to-end adapters and verified outgoing attachment delivery remain first-party source work, not only external authorization gates.

## [0.53.0-alpha.1] - Unreleased

### Fixed

- Package a dedicated console-capable browser worker and launch it hidden through an exact sibling path; frozen builds no longer treat the windowed backend as a Python `-m` interpreter.
- Dispatch worker mode before API/database initialization and fail safely when the worker installation or process launch is unavailable.
- Report the current shared build name from health instead of a stale hard-coded milestone; version synchronization now checks that endpoint's build identity.

### Added

- Extend packaged validation to synthetic loopback browser startup, observation, session stop and worker shutdown through direct RPC and the authenticated packaged API.
- Preserve source-mode operation, exact-origin policy, renderer isolation and disabled production gates; track remaining supervisor lifecycle work separately.

## [0.52.0-alpha.1] - Unreleased

### Added

- Fully decode bounded static JPEG, PNG and WebP images, validate source MIME/container and frame/dimension limits, apply orientation, and encode clean RGB/RGBA PNG pixels before gateway hashing and provider transfer.
- Add synthetic metadata, animation, corruption, size, cache and exact-upload regression coverage plus frozen-backend image decoding/rejection smoke.

### Security

- Strip embedded image metadata using a fresh pixel canvas; normalized output must also fit 5 MiB. This is not redaction of visible content or image URLs.
- Return a fixed, input-free 422 response for request-schema failures instead of reflecting Pydantic input, custom context, arbitrary field names or binary content.
- Preserve current consent, production-disabled gates and durable provider-media recovery. Signed/live acceptance and packaged browser lifecycle validation remain separate work.

## [0.51.0-alpha.1] - Unreleased

### Added

- Persist per-file cleanup intent before Gemini media transfer and encrypt validated remote resource names with record/provider/account-bound AES-GCM context; migration `20260814_0023` adds the local journal.
- Recover known resources after interruption through deletion-only startup/periodic work, with exact credential-identity matching, renewable ownership leases, bounded batches, and scheduled retries.
- Show unresolved media status in the desktop Operations/recovery area, with deletion-only retry and explicitly verified, timestamp-bound acknowledgment of unidentified uploads.
- Add synthetic repository, concurrency, lifecycle, recovery, desktop-boundary, and restore-guard regression coverage.

### Fixed

- Block new media transfer for a credential identity while another invocation or unresolved cleanup obligation owns it, including aliases of the same credentials; an invocation may own its own active image records.
- Filter recovery by configured credential fingerprint before limiting each scan, so removed credentials cannot permanently hide later eligible resources and configuration renaming does not prevent cleanup.
- Confirm deletion only on the official endpoint's 200, 204, or already-absent 404 response, close irrelevant bodies without reading them, and reject merely accepted deletion responses.
- Reject offline database restoration when the current database contains unresolved media obligations or cannot be safely inspected, including committed WAL records.

### Security

- Derive account identity from the exact API-key bytes through SHA-256 before the keyed blind index; persist neither credentials nor media bytes, upload URLs, display names, or raw provider errors in the cleanup journal.
- Preserve unknown finalization and unreadable encrypted identifiers for manual review; never guess resource names, bulk-list or bulk-delete an account's files, or reupload as recovery.
- Keep provider terms/privacy review, per-use consent, supported image limits, and production-automation gates unchanged. Local full-suite and unsigned Windows artifact evidence is recorded in the readiness audit. Protected CI, signing, and live-provider acceptance remain separate gates.

## [0.50.1-alpha.1] - Unreleased

### Fixed

- Register every valid Gemini uploaded-file name before checking remaining metadata so malformed responses still trigger cleanup.
- Stop gateway retries and fallback on ambiguous finalization or failed deletion; record a sanitized failed invocation without caching its result.
- Require current media-upload consent before cache reuse, active file state, exact file/URI identity, and trusted upload-session paths.
- Stream and bound upload-start, finalization, interaction, and deletion response bodies; treat already-absent files as successfully cleaned up.
- Correct stale shared-contract and support-diagnostic build labels and extend the version-sync test to prevent recurrence.

### Security

- Patch vulnerable npm transitive dependencies with bounded overrides, update Vitest, and raise safe minimums for httpx2 and pypdf.
- Add synthetic lifecycle failure regressions and API coverage without real media, credentials, or live provider calls.

## [0.50.0-alpha.1] - Unreleased

### Added

- Added explicitly consented JPEG, PNG, and WebP media parts with signature validation, a 5 MiB per-image limit, and a four-image request limit.
- Added official Gemini resumable Files API upload, stateless interaction use, and immediate deletion on both success and interaction failure.
- Added multimodal capability routing and media SHA-256/byte-count cache and invocation identity without retaining media bytes.

### Security

- Gemini rejects arbitrary user-supplied media URLs, non-Google upload sessions, untrusted returned file URIs, MIME mismatches, redirects, and text-only model routes.
- External-AI consent is rechecked before encrypted cache reuse, and image transfer requires separate media-upload consent.
- Failure to confirm immediate provider-file deletion fails the invocation; live use remains externally gated on reviewed provider terms, privacy, and retention settings.

## [0.45.0-alpha.1] - Unreleased

### Added

- Added combined accessibility-hidden state plus direct and ancestor provenance to observed controls and shared desktop contracts.
- Added real-Chromium and policy regressions for direct, inherited, case-insensitive, and explicit-false `aria-hidden` state.

### Security

- Accessibility-hidden controls are excluded from detected-field binding, cannot inherit native-valid completion, remain manual when required, and are rejected before approved browser execution.
- Only bounded booleans are recorded; current values, ancestor identifiers, raw attributes, full HTML, credentials, and session material remain excluded.

## [0.44.0-alpha.1] - Unreleased

### Added

- Added combined inert state plus direct and ancestor provenance to observed controls and shared desktop contracts.
- Added real-Chromium and policy regressions for direct inert controls, inert-subtree descendants, and active peer controls.

### Security

- Inert controls are excluded from detected-field binding, cannot inherit native-valid completion, remain manual when required, and are rejected before approved browser execution.
- Inert metadata consists only of booleans; current values, ancestor identifiers, full HTML, credentials, and session material remain excluded.

## [0.43.0-alpha.1] - Unreleased

### Added

- Added `inherited_disabled` provenance for controls disabled through native HTML fieldset semantics.
- Added real-Chromium and policy regressions for disabled-fieldset descendants, direct disabled controls, and the first-legend exception.

### Changed

- Native disabled observation now uses the browser's `:disabled` semantics instead of only checking the element's own attribute.

### Security

- Inherited-disabled controls enter the existing binding exclusion, manual required-field classification, and pre-action execution refusal.

## [0.42.0-alpha.1] - Unreleased

### Added

- Added combined busy state plus control and containing-form provenance to observed controls and shared desktop contracts.
- Added real-Chromium, coverage, and approved-execution regressions for case-insensitive `aria-busy=true` and false states.

### Security

- Busy controls are excluded from detected-field binding, cannot inherit native-valid completion, remain manual when required, and are rejected before approved browser execution.
- Busy metadata consists only of booleans; current values, raw attributes, full HTML, credentials, and session material remain excluded.

## [0.41.0-alpha.1] - Unreleased

### Added

- Added combined readonly state plus native and accessibility provenance to observed controls and shared desktop contracts.
- Added real-Chromium, coverage, and approved-execution regressions for native `readonly`, case-insensitive `aria-readonly=true`, and editable controls.

### Security

- Readonly controls are excluded from detected-field binding, remain manual when required, and are rejected before approved browser execution.
- Readonly metadata consists only of booleans; current values, full HTML, credentials, and session material remain excluded.

## [0.40.0-alpha.1] - Unreleased

### Added

- Added privacy-bounded `accessible_invalid` observation metadata derived from `aria-invalid`.
- Added real-Chromium and coverage regressions for non-false and case-insensitive false accessible validation state.

### Security

- A control cannot become `SATISFIED_ON_PAGE` while the portal declares it accessibility-invalid, even if native HTML validity passes.
- Current values and validation messages remain excluded; accessible invalidity does not grant action or imply provider acceptance.

## [0.39.0-alpha.1] - Unreleased

### Added

- Added bounded `aria-labelledby` name resolution and `label_source` provenance for observed controls.
- Added exact role-and-accessible-name locators for ARIA-labelled native controls and radio options.
- Added real-Chromium execution coverage for a multi-node accessible name and ARIA-labelled radio option.

### Security

- Accessible names are derived only from referenced text, normalized, and bounded; full HTML and current values remain excluded.
- Approved radio execution accepts only exact visible-label or exact role-and-accessible-name locators and remains postcondition verified.

## [0.38.0-alpha.1] - Unreleased

### Added

- Added separate `native_disabled` and `accessible_disabled` evidence to privacy-bounded observed controls and shared desktop contracts.
- Added real-Chromium and service regressions for native-disabled, case-insensitive `aria-disabled=true`, and enabled controls.

### Changed

- The combined `disabled` signal now includes either native HTML or accessibility-declared disabled state.

### Security

- Accessibility-disabled controls are excluded from binding selection, remain manual in coverage, and are rejected before approved browser execution.
- Current values, validation messages, full HTML, and credentials remain excluded from observation.

## [0.37.0-alpha.1] - Unreleased

### Added

- Added separate `native_required` and `accessible_required` evidence to privacy-bounded observed controls and shared desktop contracts.
- Added real-Chromium coverage for native-required, case-insensitive `aria-required=true`, and optional controls.

### Changed

- The combined `required` signal now includes either native HTML or accessibility-declared required state.
- `SATISFIED_ON_PAGE` now requires native-required evidence in addition to native constraint participation and validity.

### Security

- ARIA-required controls cannot inherit an unrelated passing HTML validity state and disappear from the unresolved checklist.
- Current values, validation messages, full HTML, and credentials remain excluded from observation.

## [0.36.0-alpha.1] - Unreleased

### Added

- Added explicit `visible` evidence to the privacy-bounded observed-control contract and shared desktop types.
- Added a real-browser conditional-form regression proving `display: none` and `visibility: hidden` required controls are excluded while a visible required control remains observable.

### Changed

- Browser capture filters invisible controls before the 100-control bound, radio-group construction, page fingerprint, supervised snapshots, binding selection, and required-field coverage.

### Security

- Approved field execution rejects controls without current positive visibility evidence. Existing serialized observations default to not visible and require a fresh capture instead of being trusted.

## [0.35.0-alpha.1] - Unreleased

### Added

- Added privacy-bounded `will_validate` and `constraint_satisfied` control metadata from the browser's native constraint-validation state.
- Added `SATISFIED_ON_PAGE` required-field coverage classification and count, desktop display, real-browser regression coverage, and metadata-only service tests.

### Security

- Current field values and validation messages remain excluded from observations; native validity is a boolean signal only.
- Page validity does not claim semantic correctness, approved-answer equivalence, provider acceptance, or submission success, and it grants no browser-action authority.

## [0.34.0-alpha.1] - Unreleased

### Added

- Added a read-only required-field coverage review for the current supervised page, application, and workflow.
- Added deterministic `READY_TO_EXECUTE`, `ALREADY_VERIFIED`, `MANUAL_REQUIRED`, `UNBOUND`, `STALE_BINDING`, and `AMBIGUOUS_BINDING` classifications with counts, reasons, and a metadata-only review fingerprint.
- Added authenticated API, shared desktop contracts, IPC/preload wiring, renderer summary, and service regression coverage.

### Security

- Coverage review never resumes the browser, decrypts answer text, or performs an action; it evaluates only bounded observed-control and persisted evidence metadata.
- Cross-workflow requests fail closed, optional controls are excluded, and legal, disabled, unsupported, stale, or ambiguous required controls never appear ready for automation.

## [0.33.0-alpha.1] - Unreleased

### Added

- Added a distinct `SELECT_LABEL` browser action and `SELECTED_LABEL_EQUALS` postcondition for reviewed native select fields.
- Added Playwright and service regressions proving visible-label selection with unrelated hidden values.

### Security

- Approved select execution now requires one exact, case-sensitive, unique current visible label; hidden values, case variants, unknown labels, and duplicate labels fail closed.
- Challenge select behavior remains a separate value-based contract; native confirmation, fresh binding validation, candidate-value redaction, human-only controls, and no-final-submit boundaries are unchanged.

## [0.32.0-alpha.1] - Unreleased

### Added

- Added exact visible-label semantic locators to typed observed radio options.
- Added verified `CHECK` execution and post-action checked-state validation for one unambiguous reviewed radio option.
- Added browser fixture and service regression coverage for option locator capture, successful selection, case mismatch, and duplicate-label refusal.

### Security

- Radio selection never relies on hidden HTML values; missing, changed, duplicate, case-variant, or non-label option locators fail closed.
- Existing candidate-value redaction, native confirmation, default-off execution, human-only legal/upload/custom controls, and no-final-submit boundaries remain unchanged.

## [0.31.0-alpha.1] - Unreleased

### Added

- Added exact, verified execution for current `AUTOFILL_ALLOWED` text, textarea, email, telephone, number, date, select, and checkbox bindings.
- Added migration `20260812_0022`, non-secret field-execution evidence, authenticated API routes, shared desktop contracts, native confirmation, renderer controls, and deterministic tests.
- Added a separate default-off `JAP_SUPERVISED_FIELD_EXECUTION_ENABLED` policy gate.

### Changed

- Approved execution now re-observes the live page and revalidates the complete binding fingerprint, answer revision, workflow, portal, control, locator, constraints, and permission before one action.
- The browser returns to visible user takeover after each field action.

### Security

- Sensitive action and verification values are redacted before browser-action persistence; answer text and answer-derived hashes are excluded from field-execution evidence.
- Radio groups, uploads, signatures, disclosures, legal attestations, disabled controls, custom widgets, and final submission are prohibited by this execution path.

## [0.30.0-alpha.1] - Unreleased

### Added

- Added typed, privacy-bounded browser control observations with deterministic keys, semantic kinds and locators, select/radio options, and visible constraints.
- Added current observed controls to supervised portal snapshots and direct detected-control selection in the field-binding UI.
- Added regression coverage for typed text, checkbox, and submit-control capture.

### Changed

- Field-binding previews can derive portal, page fingerprint, stable control identity, kind, label, options, and constraints from the exact current supervised observation.
- Portal, challenge, and Reference ATS services now consume validated control contracts instead of arbitrary dictionaries.

### Security

- Password controls and current form values are excluded from browser observations.
- Observed controls are returned only when the browser observation fingerprint matches the persisted supervised run. This release still performs no field fill or live-site write.

## [0.29.0-alpha.1] - Unreleased

### Added

- Added reviewed portal-field binding previews with control kind, options, observed constraints, stable control key, page fingerprint, confidence, source, compatibility evidence, and automation permission.
- Added encrypted binding persistence and migration `20260812_0021`, authenticated API routes, shared desktop contracts, guarded IPC, native approval, and operator review UI.
- Added deterministic tests for reviewed-answer eligibility, typed option matching, stale fingerprints, encrypted observed metadata, and human-only legal/signature controls.

### Changed

- Typed application answers can now be evaluated against an exact observed portal control before any future browser fill.
- Field approval recomputes the review fingerprint and pins the exact answer revision; duplicate or changed controls fail closed.

### Security

- File upload, signature, disclosure, custom-widget, and legal-attestation mappings cannot receive unattended autofill permission.
- This release creates no browser action, uses no portal credential, and performs no live-site write. Observed labels/options are encrypted at rest.

## [0.28.0-alpha.1] - Unreleased

### Added

- Added typed application answers for exact, short/long text, number, date, yes/no, multiple choice, salary, availability, technology experience, behavioral, and employer-specific questions.
- Added persisted enumerated choices, numeric bounds, date bounds, kind metadata, and migration `20260812_0020`.
- Added desktop type/constraint controls and deterministic validator regression tests.

### Changed

- Library reuse, governed-AI drafts, and reviewed operator values now pass the same type-specific validator before use or promotion.
- Yes/no, numeric/salary, and date/availability values are canonicalized for consistent reuse; invalid values fail closed.

### Security

- Structured validation is ordinary local code and does not expand provider, credential, browser, or submission access.
- Invalid model output cannot bypass review or become a reusable answer; validation rules are provenance, not candidate facts.

## [0.27.0-alpha.1] - Unreleased

### Added

- Added encrypted application-scoped question records with revision, retrieval, evidence, confidence, model/prompt/policy, character-limit, correction, and reuse provenance.
- Added library-first drafting, opt-in evidence-bounded governed-AI drafting, unresolved-question capture, desktop review, and separate reviewed-answer promotion.
- Added migration `20260812_0019` plus authenticated draft, list, review, and promotion API/desktop contracts.

### Changed

- Reusable answers are now a promotion outcome rather than an automatic side effect of encountering or generating an application answer.
- Promotion atomically updates the application record and creates the locked library entry, immutable first revision, and retrieval chunk; stale revisions fail closed.

### Security

- Model drafts must cite only retrieved locked candidate claims, remain review-required, and cannot silently become profile facts or reusable answers.
- External AI requires explicit consent through the existing employment-sensitive gateway. This release uses no portal password, browser profile, test-account secret, or live-site write.

## [0.26.0-alpha.1] - Unreleased

### Added

- Added desktop creation, correction, evidence linking, permission controls, and encrypted revision-history inspection for reusable application answers.
- Added optimistic revision checks and immutable answer history through migration `20260812_0018`.
- Added authenticated API routes to update a reviewed answer and list its revision history.

### Changed

- Reviewed answer creation and correction now require an explicit backend confirmation phrase plus native desktop review.
- Current answer state, immutable revision history, and its retrieval index now commit atomically. Removing approval or lock removes the answer from future retrieval without altering candidate facts.

### Security

- Evidence links accept only locked, verified claims from the same candidate profile; question and answer text remain encrypted at rest in both current and historical rows.
- Stale corrections fail closed with a conflict response. This release uses no portal password, browser profile, provider credential, external model, or live-site write.

## [0.25.0-alpha.1] - Unreleased

### Added

- Added deterministic resume-variant ranking against job title, requirements, job-family tags, operator preferences, and an optional primary-resume preference.
- Added an exact-review approval flow that atomically updates the application's immutable document-version selection and creates a durable selection audit through migration `20260812_0017`.
- Added desktop import metadata controls and an explainable ranked-review panel with native confirmation.

### Changed

- Resume import no longer hides a fixed `General` label: operators can name variants, attach job-family tags, and mark a primary resume before choosing the local file.
- Application document selection now uses stable tie-breaking and shows every scoring reason; the top recommendation remains advisory and any reviewed candidate can be selected.

### Security

- Selection recomputes a SHA-256 fingerprint over the application, current job/requirements, eligible immutable versions, ranking results, exclusions, and preferences. Stale or unreviewed choices fail closed.
- Ranking is local and deterministic. It adds no provider credential, browser login, external AI, or portal-write surface; imported contents remain encrypted at rest.

## [0.24.0-alpha.1] - Unreleased

### Added

- Added professional and compact DOCX/PDF templates with deterministic local rendering.
- Added opt-in governed AI evidence reranking classified as employment-sensitive, plus explicit external-provider consent and visible deterministic fallback.
- Added persisted generation-audit fields for template, requested ranking mode, and actual ranking method through migration `20260812_0016`.

### Changed

- Tailored preview fingerprints now bind template, requested ranking mode, actual ranking method, fallback notice, selected evidence IDs, requirement matches, and exact content.
- The desktop review flow exposes template/ranking controls and displays the ranking method before native generation approval.

### Security

- Only locked, verified, application-approved claim statements cross the governed reranking boundary. External routes still require explicit consent; highly sensitive and restricted data remain blocked by the AI Gateway.
- Missing, unavailable, policy-rejected, or invalid reranking output falls back visibly to deterministic token overlap. Evidence IDs, no-fabrication behavior, generation fingerprints, encryption, and explicit approval remain authoritative.

## [0.23.0-alpha.1] - Unreleased

### Added

- Added optional row, column, and table coordinates to the backward-compatible document layout-block contract.
- Added deterministic fixtures for a two-column PDF résumé and a DOCX containing a table between paragraphs.

### Changed

- New PDF imports reject decoded page content streams above 20 MiB, use pypdf layout mode, split fixed-width lines into bounded blocks, and apply column-major reading order only when at least two repeated rows expose well-separated repeated column starts.
- New DOCX imports follow top-level document order so tables are no longer moved after all paragraphs. Parser provenance advances to `pypdf-layout/2` and `python-docx-layout/2`.

### Security

- Existing file/page/character/block/archive/OCR/conversion limits, isolated helper processes, encryption, hashes, evidence IDs, and explicit claim review remain unchanged.
- Column detection is deterministic and emits a review warning; the build does not claim perfect semantic understanding of graphics, floating text boxes, spanning content, nested tables, or arbitrary PDF geometry.

## [0.22.0-alpha.1] - Unreleased

### Added

- Added a native Google Gemini Interactions API adapter for stateless text completion, structured JSON output, client-side function declarations/calls, usage accounting, and bounded batch embeddings.
- Added an explicit `GEMINI` provider kind and configuration factory routing so the secondary cloud path no longer depends on the OpenAI-compatible wire contract.
- Added sanitized deterministic adapter tests for request/response translation, embeddings, fixed endpoint validation, and unsupported image-URL rejection.

### Changed

- The AI Gateway can now route and fall back across genuinely independent OpenAI-compatible, Gemini, and loopback llama.cpp adapters while preserving existing consent, classification, budget, timeout, schema, and tool-call enforcement.
- Gemini requests opt out of server-side interaction storage and place API credentials only in the required `x-goog-api-key` header to the exact Google Generative Language API host.

### Security

- Gemini credentials cannot be sent to an operator-configurable host or path; the adapter requires the exact HTTPS `generativelanguage.googleapis.com/v1beta` base URL, disables redirects, bounds response bodies, and emits sanitized failures.
- Remote image URLs are rejected until a separately governed trusted upload, MIME validation, and retention boundary exists. This release makes no live-provider availability, quota, privacy-policy, or production-readiness claim.

## [0.21.0-alpha.1] - Unreleased

### Added

- Added authenticated, manual Google Calendar and Outlook Calendar synchronization across a one-day lookback and 60-day future window.
- Added encrypted local calendar-event snapshots, deterministic full-window reconciliation, stale-event removal, and Alembic migration `20260811_0015`.
- Added privacy-safe 24-hour and one-hour interview reminders derived from the local snapshot, plus calendar sync controls and sanitized reconciliation status in Electron.

### Changed

- Desktop notification polling reads locally persisted calendar state and never polls Google or Microsoft on the 60-second notification interval.
- Google Calendar reads explicitly expand recurring instances and omit deleted events; Outlook Calendar reads omit cancelled instances. All-day Google events are normalized without failing the synchronization batch.

### Security

- Calendar titles, attendees, conferencing URLs, locations, and provider event identifiers are encrypted at rest and excluded from sync-result and notification text.
- Live calendar access still requires owner-registered OAuth clients, owner-controlled browser authorization, reviewed least-privilege scopes, and provider approval; fixtures contain no credentials or private account data.

## [0.20.0-alpha.1] - Unreleased

### Added

- Added encrypted, account-bound synchronization state for Gmail and Outlook through Alembic migration `20260811_0014`.
- Added Gmail partial synchronization with mailbox history IDs, `messageAdded` filtering, bounded history pagination, and one-time full recovery for expired history state.
- Added Inbox-scoped Microsoft Graph message delta synchronization with complete encrypted delta links, created-message filtering, and one-time recovery for provider-requested sync resets.

### Changed

- Provider message synchronization now reports a sanitized initial, incremental, or recovery mode and cursor update time without exposing cursor values.
- The desktop sync result explains whether the completed operation was initial, incremental, or recovery-based.

### Security

- Opaque cursors and account-binding fingerprints are encrypted at rest, never cross the backend boundary, and advance only after all returned messages are validated and durably imported.
- Microsoft delta links remain limited to HTTPS on the exact Graph host, default TLS port, and fixed Inbox delta path; all provider pages, items, link lengths, MIME data, responses, and recovery attempts remain bounded.
- A changed OAuth credential reference or account hint invalidates prior synchronization state, preventing cross-account cursor reuse.

## [0.19.0-alpha.1] - Unreleased

### Added

- Added an always-visible in-app notification center and opt-in native desktop delivery for intervention, provider-message, follow-up, backup, and update action states.
- Added a typed, privacy-safe notification projection with fixed workbench destinations, bounded 60-second polling, a maximum of 50 active items, and no more than five new native alerts per refresh.
- Added bounded local persistence for the native-delivery preference and 500 stable delivered identifiers, plus collection, deduplication, privacy, renderer interaction, and accessibility coverage.

### Changed

- Electron main now derives notification state from the existing authenticated workflow, challenge, communication, follow-up, backup, and update contracts and focuses the appropriate workbench section when an alert is selected.
- The shared contract build identity is synchronized with the active release instead of retaining the older Document Ingestion Resilience identity.

### Security

- Native notification titles and bodies never include employer, job, candidate, sender, recipient, subject, message, follow-up reason, provider identifier, diagnostic, credential, or token content.
- Native delivery is off by default, unsupported platforms retain in-app alerts, state input is limited to 64 KiB, malformed state fails closed, and notification activation accepts only four fixed local destinations.

## [0.18.0-alpha.1] - Unreleased

### Added

- Added authenticated provider-configuration status, validation, encrypted import, and clear operations with a native desktop JSON picker and explicit confirmation.
- Added an AES-256-GCM encrypted singleton configuration repository and Alembic migration, with sanitized provider/scope/capability summaries and persisted update time.
- Added desktop interaction and backend API/repository/migration coverage for configuration import, environment precedence, encryption, clearing, and secret-field rejection.

### Changed

- `JAP_COMMUNICATION_CONFIG_JSON` is now the explicit managed-deployment override; encrypted desktop configuration is used only when the environment value is absent.
- Provider connection controls now explain whether configuration is absent, encrypted locally, or environment-managed before account authorization begins.

### Security

- Configuration files are limited to 64 KiB, require at least one provider or OAuth client, reject unknown fields including passwords/tokens/client secrets, and never expose raw JSON or client IDs to the renderer or API response.
- Clearing a configuration requires native confirmation and does not claim to revoke provider consent or silently destroy retained encrypted OAuth credentials.

## [0.17.0-alpha.1] - Unreleased

### Added

- Added authenticated, desktop-accessible Gmail and Outlook message synchronization with encrypted record storage, provider/message deduplication, and sanitized fetched/imported/duplicate counts.
- Added bounded multi-page reads for Gmail, Outlook mail, Google Calendar, and Outlook Calendar using each provider's official continuation contract.
- Added Outlook attachment-name metadata retrieval without downloading attachment content, plus desktop interaction coverage for connected-provider synchronization.

### Changed

- Gmail MIME traversal is iterative and bounded; duplicate message identifiers and attachment names are suppressed before persistence or display.
- Provider reads now reject oversized responses, excessive pages/items, invalid collections, repeated continuation state, and overlong attachment or continuation metadata.

### Security

- Microsoft Graph continuation URLs must remain HTTPS on the exact Graph host, port, API path, and contain no user information or fragment before the bearer token is sent.
- Attachment reads select metadata only, ignore inline resources, never return bytes to Electron, and remain limited to 100 attachment names per message.

## [0.16.0-alpha.1] - Unreleased

### Added

- Added opt-in legacy DOC ingestion through an explicitly configured LibreOffice executable, fixed shell-free arguments, an isolated temporary profile, a strict timeout, bounded converted output, and mandatory DOCX reparsing.
- Added opt-in scanned-PDF OCR using permissively licensed PDFium rendering and an explicitly configured Tesseract executable, with page, DPI, pixel, character, block, and process-time limits.
- Added durable extraction warnings and desktop-visible import notes so incomplete page extraction is not silently treated as complete evidence.

### Changed

- Added DOC to the desktop document picker and made ReportLab an explicit runtime dependency instead of relying on the development environment during packaging.
- Added DOCX archive entry and expanded-size preflight checks before parsing, and packaged PDFium's required third-party license material with the backend.

### Security

- Converter and OCR executable paths must be absolute, point to an approved executable name, and are never executed through a shell. Password-protected PDFs remain rejected.
- External helpers receive fixed arguments and a minimal environment that excludes backend keys and tokens, run without stdin or a visible Windows console, use isolated temporary home/temp/app-data paths, and fail closed on timeout, invalid output, oversized output, or untrusted configuration.

## [0.15.0-alpha.1] - Unreleased

### Added

- Added deterministic, evidence-bound resume and cover-letter generation in DOCX and PDF formats for a selected application, using only locked verified claims approved for application use.
- Added a review preview with matched requirement IDs, unresolved required requirements, exact evidence claim IDs, and a fingerprint that must still match when the user approves generation.
- Added encrypted generated-document storage, durable generation audits, exact submitted-document evidence, and migration `20260811_0012`.
- Added desktop controls for choosing an application, document kind, output format, and variant, reading every generated paragraph, approving the exact reviewed output, and saving decrypted bytes through an owner-controlled native destination dialog.

### Changed

- Reference ATS confirmation now retains the exact verified upload version, filename, SHA-256 digest, role, and upload fingerprint after identifier-backed submission confirmation.
- Tailoring uses deterministic meaningful-token matching and excludes generic requirement language so a claim cannot qualify solely through words such as `experience`, `required`, or `preferred`.
- Generated files become ordinary encrypted candidate document versions and can be selected explicitly by later application workflows without creating new circular candidate claims.

### Security

- Generation fails closed when there is no matching locked evidence, the preview fingerprint changes, or the exact approval phrase is absent.
- Submitted-document capture rejects a changed hash, a portal-displayed filename mismatch, a cross-profile document, or a missing retention confirmation; repeated identical captures are idempotent.
- Generated bytes and extracted text remain encrypted at rest. Generation audits persist evidence identifiers and fingerprints, not candidate document text or account credentials.
- Decrypted export bytes are fetched only by the Electron main process over the authenticated loopback API after generation and are never exposed to the sandboxed renderer.

## [0.14.0-alpha.1] - Unreleased

### Added

- Added supervised live-portal runs for the named portal catalog, with visible persistent browser profiles, exact-origin allowlists, durable run state, and append-only per-step evidence.
- Added explicit manual-intervention states for login, MFA, CAPTCHA, assessments, legal attestations, final submission, and changed-site detection.
- Added authenticated portal run APIs and a desktop workbench for starting a portal, capturing a fresh page fingerprint, reviewing intervention status, submitting the exact reviewed application, and stopping while preserving the trace.

### Changed

- Named portals can now execute through a generic supervised boundary when both automation and supervised-portal gates are enabled and the specific portal is allowlisted; catalog entries remain production-disabled.
- Browser observations from start, capture, action, resume, and restart are checked against exact allowed origins. A page-driven origin escape now forces user takeover and stops automated action.
- Final submission requires a separately enabled submission gate, the current page fingerprint, exactly one recognized submit control, an exact approval phrase, and a fresh identifier-backed confirmation page.

### Security

- Passwords, MFA codes, CAPTCHA answers, legal attestations, and signatures are never application configuration. Sign-in and challenges remain direct user actions in the visible browser.
- All supervised portal capability gates default to disabled, HTTP is limited to loopback fixtures, and live evidence does not change `production_enabled` without separate terms, authorization, and release approval.
- Uncertain submission outcomes fail closed as `SUBMISSION_UNCERTAIN`; they are never reported as confirmed applications.

## [0.13.0-alpha.1] - Unreleased

### Added

- Added OAuth 2.0 Authorization Code with PKCE using one-time, encrypted authorization sessions, strict state validation, access-token refresh, and local/provider revocation boundaries.
- Added encrypted OAuth credential persistence and migration `20260811_0010`; access and refresh tokens never cross the local API or renderer contract.
- Added official HTTP adapters for Gmail, Outlook mail through Microsoft Graph, Google Calendar, and Outlook Calendar, with deterministic `httpx.MockTransport` contract coverage.
- Added desktop connection and revocation controls that open only allowlisted Google or Microsoft authorization hosts in the system browser.

### Changed

- Integration health now reports the reviewed scope count, account hint, and effective read/write boundary without exposing tokens.
- Communication configuration accepts public desktop OAuth client registrations and rejects raw client secrets, access tokens, passwords, and unknown fields.
- The loopback OAuth callback is authenticated by a high-entropy, ten-minute, one-time state capability instead of exposing the desktop API token to the system browser.

### Security

- OAuth code verifiers and token sets are encrypted with context-separated local encryption before persistence; database rows contain only opaque references and sanitized metadata.
- Requested scopes are checked against provider-specific allowlists before authorization starts, and expired sessions or replayed callbacks fail closed.
- Provider clients remain unconfigured until the owner supplies a registered public client ID and manually approves the displayed scopes; no password-based sign-in is supported.

## [0.12.2-alpha.1] - Unreleased

### Added

- Expanded every named Phase 9 portal replay profile from a single search fingerprint to search, job-detail, application-form, verified-confirmation, and identifier-free confirmation cases.
- Added automatic page-type classification across bounded portal fingerprint rules and explicit replay coverage evidence for the desktop and operations dashboard.
- Added a requirements traceability audit that separates implemented source behavior, replay-only behavior, deferred roadmap scope, and external launch evidence.

### Changed

- Raised portal fingerprint acceptance from partial signal matching to the rule-specific confidence threshold, defaulting to complete required-signal coverage.
- Added bounded fingerprint contracts for login, MFA, CAPTCHA, document upload, questionnaires, assessments, review, and confirmation pages.
- Reclassified the product honestly as an alpha foundation rather than calling the entire long-term product source-complete.

### Security

- Confirmation replay validation now proves both positive identifier-backed confirmation and fail-closed identifier-free behavior for every named portal.
- Named portal execution and provider writes remain production-disabled; replay coverage does not grant live-site authority.

## [0.12.1-alpha.1] - Unreleased

### Changed

- Refreshed the supported Node 24 and pnpm 11 development baseline, including Node 24 type declarations, accessibility tooling, icons, linting, and DOM test matchers.
- Re-aligned the desktop and contracts test workspaces to the newest Vite 7 versions supported by `electron-vite@5`; unsupported Vite 8 and Node 26 peer graphs are no longer auto-installed.
- Validated FastAPI 0.141, mypy 2, ReportLab 5, and Starlette's `httpx2` test client while retaining bounded dependency ranges.
- Moved GitHub checkout, Node setup, and Python setup workflows to their current Node 24-compatible major releases.
- Grouped future Dependabot minor and patch updates by ecosystem and capped simultaneous pull-request volume.

### Security

- Raised the PyPDF floor to 6.15.0 to exclude releases affected by `PYSEC-2026-3655` and `PYSEC-2026-3656`.
- Retained all production-disabled portal/provider boundaries and fail-closed signing requirements while refreshing audited build dependencies.
- Required the same coverage, package smoke, dependency-audit, secret-scan, and dual-language CodeQL gates as the production-hardening candidate.

## [0.12.0-alpha.1] - Unreleased

### Added

- Frozen Python backend runtime and Windows NSIS packaging with unpacked-app CI smoke coverage and release-time SPDX SBOM generation.
- Signed prerelease update checks, explicit download/install controls, and fail-closed production signing configuration.
- Redacted support diagnostics covering queue, recovery, sessions, storage, portal health, workflow events, model metrics, sanitized errors, and trace metadata.
- Controlled offline restore execution that stops and restarts the backend, verifies the reviewed SHA-256 fingerprint, and preserves the previous database.
- Automated accessibility checks, 2,000-job diagnostic stress coverage, packaged-backend health checks, and scheduled portal replay regression.
- An enforced 80% backend coverage floor, Python dependency audit, dual-language CodeQL analysis, packaged offline-restore drill, and explicit production failure-injection/readiness matrices.

### Security

- Production release packaging requires a signing certificate and verifies update publisher signatures.
- Diagnostic exports omit secrets, candidate content, error values, full paths, browser artifacts, and trace contents.
- Restore application remains outside the live HTTP API and requires a staged plan, exact fingerprint, explicit desktop confirmation, and an offline database handle.

## [0.11.0-alpha.1] - Unreleased

### Added

- Audit-reconciled application, interview, model-cost, and portal-health dashboard metrics with explicit attempted-versus-confirmed submission reporting.
- Versioned outer-encrypted local backups with consistent SQLite snapshots, encrypted document inclusion, archive and per-entry SHA-256 verification, persisted schedules, and fail-closed cloud-provider boundaries.
- Integrity-gated selective restore staging with stable review fingerprints and an offline-only application gate that preserves the prior database before replacement.
- Ed25519 signed entitlement verification, offline grace evaluation, fail-closed payment-provider interfaces, and recovery-focused in-app help.
- Authenticated operations APIs plus sandboxed desktop controls for backup creation, verification, scheduling, restore staging, reports, licensing state, and tutorials.

### Security

- Backup archives are encrypted before leaving application storage and reject tampering, unsafe paths, missing entries, and authentication failures.
- Restore application is unavailable through the live HTTP and renderer boundary; an exact staged fingerprint and fixed confirmation phrase are required by the offline service.
- Expired, invalid, absent, or development licenses retain backup verification and recovery access. Device identity uses a public-key field rather than mutable hardware addresses.

## [0.10.0-alpha.1] - Unreleased

### Added

- Normalized Gmail and Outlook message contracts, deterministic classification, application correlation, recruiter-response drafts, and attachment/version verification.
- Encrypted communication analyses and outbound draft payloads plus durable calendar plans, follow-up schedules, and mutation audits in Alembic migration `20260805_0008`.
- Fingerprinted, idempotent send and calendar mutation gates with provider-issued confirmation identifiers and fail-closed disabled adapters.
- Google Calendar and Outlook Calendar conflict ranking with time-zone, working-hour, attendee, meeting-link, and before/after event evidence.
- Sanitized Gmail, Outlook, and calendar replay adapters, authenticated Communication API routes, daily summaries, and desktop provider-health and message-review views.

### Security

- OAuth tokens are represented only by opaque credential references and must resolve through an operating-system credential broker; tokens never cross renderer IPC or enter SQLite.
- Message bodies, subjects, recipients, reply text, calendar details, and prior-event snapshots are authenticated ciphertext at rest.
- Live provider reads and writes are disabled by default. Every write requires an exact persisted fingerprint and idempotency key, and remains unconfirmed until the provider returns an immutable resource identifier.

## [0.9.0-alpha.1] - Unreleased

### Added

- Typed generic-agent portal definitions for LinkedIn, Indeed, Monster, CareerBuilder, Dice, ZipRecruiter, Glassdoor, company careers sites, Workday, Taleo, and Greenhouse.
- Per-portal domain boundaries, capability declarations, page fingerprints, confirmation rules, limitations, support status, and adapter versions.
- Authenticated portal catalog, page-identification, and replay-validation APIs.
- Sanitized replay corpus with per-portal fingerprint accuracy and confirmation false-positive metrics.
- Desktop portal health cards that distinguish replay validation from production enablement.

### Security

- All Phase 9 portal definitions remain production-disabled and cannot execute live actions.
- Weak fingerprints, unknown page types, unsanitized replays, and identifier-free confirmation signals fail closed.
- The loopback Reference ATS remains the only executable submission integration.

## [0.8.0-alpha.1] - Unreleased

### Added

- Durable CAPTCHA, questionnaire, quiz, and timed-assessment sessions with typed detection, question extraction, visible-timer synchronization, persisted events, and Alembic migration `20260805_0007`.
- Verified answer execution for text, select, checkbox, and true/false controls, with required, option, and character-limit validation.
- Candidate answer suggestions restricted to encrypted contact facts and locked approved application answer-library records.
- Provider-independent fast-text, strong-reasoning, multimodal, long-context, cache, and low-confidence escalation recommendations for the governed AI Gateway.
- Recovery refresh that re-observes the browser, detects challenge drift, invalidates stale verification evidence, and preserves answer values for supervised re-verification.
- Authenticated `/api/v1/challenges` routes, validated Electron IPC, and a desktop challenge panel for detection, answers, CAPTCHA handoff, review, and completion.
- Real-Playwright assessment and CAPTCHA fixtures covering timer capture, answer verification, explicit completion, saved-state resume, events, authentication, and repeatable migrations.

### Security

- CAPTCHA and legal/signature fields require direct user intervention; no solver credentials or bypass service are accepted.
- Challenge completion requires the exact current review fingerprint and fixed confirmation phrase.
- Page changes invalidate previously verified answers during recovery, and model routing remains advisory behind the AI Gateway.
- Production portal automation, production submission, email, and calendar integrations remain disabled.

## [0.7.0-alpha.1] - Unreleased

### Added

- Typed reference ATS adapter with loopback JSON discovery, browser-observed job identity validation, capability declaration, canonical field mapping, and strong confirmation rules.
- Complete persisted workflow from search, extraction, deduplication, fit scoring, eligibility, and resume selection through multi-page form completion, upload verification, review, confirmed fixture submission, and tracking.
- Portal-run, job-requirement, fit-score, workflow-event, browser-action, screenshot, confirmation-evidence, and trace persistence.
- Authenticated `/api/v1/portals` prepare, list, read, and confirm endpoints plus validated Electron IPC and a supervised desktop portal panel.
- Deterministic real-Playwright regression fixture covering job reuse, evidence-backed qualification, required fields, upload, approval mismatch, confirmation code, trace creation, and cleanup.
- Alembic migration `20260805_0006` for portal-run evidence.

### Security

- Reference ATS discovery and submission reject every non-loopback origin regardless of the broader automation setting.
- Encrypted resumes are decrypted only into a session-scoped upload directory, which is removed immediately after verified upload and again on stop.
- Submission requires an exact persisted review fingerprint and explicit phrase; a click alone can never produce `SUBMISSION_CONFIRMED`.
- Production portal automation, production submission, email, and calendar integrations remain disabled.

## [0.6.0-alpha.1] - Unreleased

### Added

- Provider-independent AI Gateway contracts and authenticated `/api/v1/ai` routes.
- OpenAI-compatible adapter shared by primary cloud, secondary cloud, and loopback llama.cpp providers.
- Capability-aware model registry and per-task routing policies with bounded retries, fallback, timeouts, and cost budgets.
- Text, multimodal input, strict structured output, bounded function calls, embeddings, and reranking.
- Versioned task-specific prompt registry with untrusted-data separation and locked-fact precedence.
- Routine, Employment Sensitive, Highly Sensitive, and Restricted privacy classifications with external-consent and redaction policy.
- AES-256-GCM encrypted, profile/source/model/prompt/schema/privacy-versioned response cache.
- Sanitized model invocation records with hashes, route, usage, costs, attempts, latency, status, and error classification.
- Coordinator, qualification, form interpretation, answer, verification, and recovery agents.
- Deterministic evaluation harness and provider, privacy, fallback, validation, cache, agent, API, and migration fixtures.

### Security

- External providers require HTTPS, explicit routing permission, and user consent; local endpoints require loopback.
- Highly Sensitive and Restricted data cannot be transmitted to external models.
- Provider secrets, prompts, candidate inputs, and plaintext outputs are excluded from invocation logs.
- Model responses and tool calls fail closed unless their declared JSON schemas validate.
- Production application submission remains disabled.

## [0.5.0-alpha.1] - Unreleased

### Added

- Encrypted candidate document storage with bounded PDF, DOCX, RTF, TXT, and Markdown extraction.
- Resume variants and job-family tags with evidence sources and versioned extraction metadata.
- Strict deterministic claim proposals for contact details, skills, certifications, and dated experience.
- Explicit review, correction, verification, sensitivity, permitted-use, and locked-fact controls.
- Reproducible skill-experience calculations that merge overlapping employment periods.
- Approved answer library with encrypted content, evidence requirements, reuse permission, and provenance.
- Privacy-preserving hybrid retrieval using blind token indexes and keyed deterministic vectors.
- Authenticated Candidate Knowledge API, validated desktop IPC, native import picker, and review UI.
- Candidate Knowledge migration, extraction fixtures, encryption checks, API tests, and release metadata.

### Security

- Original documents, extracted layouts, questions, answers, and retrieval content are encrypted at rest.
- Retrieval indexes contain no candidate plaintext and exclude proposed, rejected, unlocked, or superseded facts.
- Generated or extracted content cannot replace an existing locked verified canonical fact.
- Production application submission and external AI/provider integrations remain disabled.

## [0.4.0-alpha.1] - Unreleased

### Added

- Isolated Playwright browser worker with a narrow JSON-lines command boundary.
- Persistent Chromium, Google Chrome, and Microsoft Edge profile contracts.
- Minimized observations for tabs, accessibility, relevant controls, validation, dialogs, console/network failures, uploads, downloads, screenshots, and page fingerprints.
- Declarative semantic actions with preconditions, intended results, bounded retries, permissions, confirmation state, and post-action verification.
- Durable browser session/action repositories, migrations, encrypted workflow checkpoints, takeover/return, trace capture, and restart recovery.
- Authenticated browser-runtime API and read-only desktop session status.
- Deterministic multi-page fixture validation that completes across a real Chromium restart.

### Security

- Production portal origins remain locked; development sessions accept loopback origins only.
- Renderer IPC exposes browser session status but no generic browser action or network proxy.
- Browser profiles, screenshots, traces, candidate data, tokens, and runtime databases remain outside source control.

## [0.3.0-alpha.1] - Unreleased

### Added

- Managed Electron backend supervision with migration startup, readiness polling, failure status, and clean shutdown.
- Ephemeral authenticated localhost API sessions owned by the Electron main process.
- Operating-system-protected desktop master-key storage through Electron `safeStorage`.
- Validated typed IPC for candidate creation, workflow creation, queue reads, controls, and backend status.
- Live Workbench UI for encrypted profile setup, durable mock workflows, persisted events, restart recovery, and user-facing errors.
- Atomic workflow-event and application-state persistence for desktop controls.
- API authentication, Workbench control, restart-recovery, renderer, and IPC-boundary tests.

### Security

- The renderer receives no API token, encryption key, filesystem capability, database handle, or generic network proxy.
- Privileged API routes require a timing-safe token comparison when the desktop configures a token.
- Production submission and all external integrations remain disabled.

## [0.2.0-alpha.1] - Unreleased

### Added

- Core domain contracts for candidate profiles, evidence, documents, jobs, requirements, fit scores, applications, answers, checkpoints, model invocations, and errors.
- Normalized SQLite Core schema and repeatable Alembic migration.
- Repository protocols and SQLAlchemy implementations for candidates, jobs, applications, and checkpoints.
- Candidate, job, application, encrypted-backup, and resumable-checkpoint local APIs.
- AES-256-GCM envelopes with record-specific authenticated context and pluggable key providers.
- Tests for tamper detection, ciphertext-only storage, encrypted backup/restore, checkpoint resume, APIs, and migration repeatability.

### Security

- Candidate contacts and checkpoint payloads are encrypted at rest.
- The master key is loaded only when protected data is accessed and is not stored in application settings.
- Production automation and external account integrations remain disabled.

## [0.1.0-alpha.1] - Unreleased

### Added

- Foundation monorepo and reproducible toolchain.
- Secure Electron/React desktop shell.
- FastAPI backend with loopback configuration and health API.
- Canonical workflow states, transition validation, SQLite event model, and Alembic migration.
- Shared TypeScript contracts, starter tests, CI, security scanning, and governance documentation.

### Security

- Renderer sandbox and context isolation are enabled.
- Production automation and external account integrations remain disabled in this alpha.
