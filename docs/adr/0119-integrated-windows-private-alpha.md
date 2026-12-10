# ADR-0119: Integrated Windows private alpha

- Status: Accepted for private-alpha qualification
- Build: Integrated Windows Private Alpha `v0.85.0-alpha.1`
- Schema: `20261108_0040` (unchanged)

## Context

The source checkpoint `dcad2a2` contains substantially more than the earlier
LinkedIn identity milestone: reviewed jobs and readiness, search and recurring
preparation, employer handoff, bounded application authority and continuation,
scheduled grants, final-review receipts, and their desktop contracts. The
standard v0.82 NSIS installer and the November 7 portable validation package do
not qualify all of that integrated source. A developer needs one current,
reproducible Windows candidate with clear operating limits before live-provider
acceptance.

## Decision

Use one synchronized build name and semantic alpha version across VERSION,
build.json, Python distribution/runtime metadata, npm packages, shared contracts,
health responses, and diagnostics. Keep the existing schema head; this release
adds no data migration solely to change its label.

Build the bundled backend, browser worker, full Chromium runtime, desktop, and
NSIS installer from one frozen candidate. Give the private-alpha package its own
application/workspace identity and omit its update feed so evaluation can occur
alongside an existing installation without adopting that installation's data or
updates. Preserve user workspaces and never use the alpha to bypass restore
admission or encryption-key ownership.

Keep browser, field-execution, and submission capabilities off by default.
Next-start capability settings, provider/account setup, saved-source readiness,
application grants, scheduling grants, and final-submission review remain
independent boundaries. The private-alpha build supplies no live-provider
authorization and does not change existing user runtime settings.

## Packaged runtime reproducibility

`build_browser.ps1` provisions the current Playwright Chromium revision into a
fresh directory under ignored `artifacts/`, verifies the full browser executable,
and then promotes that directory to `apps/desktop/browser-dist`. Any previous
browser build cache moves to a distinct ignored `artifacts/` directory so it can
be recovered rather than shipping stale browser revisions. Build targets are
resolved inside the repository and reparse-point targets are rejected. Failed
staging does not authorize falling back to a developer's browser cache.

The packaged-backend smoke explicitly sets `PLAYWRIGHT_BROWSERS_PATH` to the
built or installer-delivered browser bundle it is checking. This prevents a
successful smoke from depending on the workstation's unrelated Playwright
cache. Backend, worker and browser must be qualified as one delivered runtime.

The frozen backend specification conditionally includes
`codex-rejected-cas.pem` beside the frozen standard library when the build
Python distribution supplies that file beside `ssl.py`. That distribution's
`SSLContext` initialization depends on the policy data. Carrying the file
preserves the existing rejection/verification policy; the packaging fix does
not disable certificate verification or replace the policy with a new trust
configuration. The first packaged smoke exposed a missing-file error during
`SSLContext` initialization. Its failed result remains distinct from the
rebuilt candidate's subsequent qualification. Both rebuilt backend smoke copies
later passed as recorded in the [December 10 qualification record](../architecture/2026-12-10-private-alpha-qualification.md);
the initial failure remains part of that history.

## Qualification and evidence

Record separate source, packaged-backend, delivered-runtime, installed-Windows,
signed-update/rollback, and authorized live-provider results. Historical source
counts and artifact hashes remain historical. Only a completed check against the
named current candidate may be marked passed; blocked, failed, and unrun checks
remain explicit.

Local qualification includes dependency/security review, formatting, linting,
typing, applicable automated suites, version synchronization, production build,
both backend smoke copies, supervisor/recovery protocols, artifact hashes and
signature status, and a separate-workspace installed-app check. Physical
sleep/network/storage/accessibility acceptance and signed update/rollback are
recorded only when actually exercised. Unsigned private-alpha acceptance does
not satisfy signed production publication.

## Consequences

The current implementation becomes reviewable and testable as one private
Windows candidate. Users can evaluate local profile/document/job preparation and
tracking while all external actions retain their existing gates. Remaining
product scope includes pagination, broader provider/control coverage, practical
recurring full-posting handoff, unattended operation, communications outcomes,
and authorized live acceptance. No first-party feature is declared complete
merely because packaging succeeds.
