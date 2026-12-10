# Integrated Windows Private Alpha qualification

Date: 2026-12-10. Build: **Integrated Windows Private Alpha
`v0.85.0-alpha.1`**. Schema: `20261108_0040`.

Runtime source commit: `50f6af5642d2dca84ca68580750bbb61b009d8e2`, on
`codex/integrated-windows-private-alpha-v0.85.0-alpha.1`. This document records
current local evidence. It does not transfer historical v0.82/v0.84 results or
declare a public, signed, feature-complete or live-provider-qualified release.

## Available private candidate

The unsigned installer is
`release/private-alpha/Job-Apply-Pro-Private-Alpha-0.85.0-alpha.1-x64.exe`.
It uses application ID `com.jobapplypro.desktop.privatealpha` and product name
**Job Apply Pro Private Alpha**, with a separate installation/workspace identity
and no update feed. Browser, field-execution and submission capabilities default
to off. The existing ordinary installation and its workspace are not replaced.

## Verification status

| Evidence                                                                                     | Current result                                                                                                                                                                                                                                                                                                                                                |
| -------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Full backend regression and combined coverage                                                | Passed: 3,359 tests across 143 modules in four batches (847 + 933 + 747 + 832), with no failures, errors or skips. Combined coverage is 88.57%: 23,943 covered statements of 27,032, with 3,089 missed.                                                                                                                                                       |
| Default desktop suite                                                                        | 1,101 passed; two package-only tests intentionally skipped.                                                                                                                                                                                                                                                                                                   |
| Formatting, lint, Python/TypeScript typing, version consistency and production desktop build | Passed for the current source; preserved warnings/limitations are described below where applicable.                                                                                                                                                                                                                                                           |
| Built-backend smoke                                                                          | Passed against the current backend, worker and explicitly selected built browser bundle.                                                                                                                                                                                                                                                                      |
| Delivered-backend smoke                                                                      | Passed against `release/private-alpha/win-unpacked/resources/backend` and its matching delivered browser bundle.                                                                                                                                                                                                                                              |
| Delivered supervisor and native recovery-controller protocols                                | Both passed (2/2); these opt-in protocols are separate from the two default-suite skips.                                                                                                                                                                                                                                                                      |
| Installed Windows local workflow smoke                                                       | Passed for a separate test workspace: candidate profile, one synthetic resume version, eight proposed claims, and a mock workflow. Native document picker and Windows `safeStorage` key protection were exercised.                                                                                                                                            |
| Installed backup and restore staging                                                         | Backup verified and restore staged; physical installed-app restore was not applied. Packaged automated restore coverage is a separate result.                                                                                                                                                                                                                 |
| Isolated fixture uninstall/reinstall retention and reopen                                    | Retention passed: the 1,396,736-byte database and 75-byte protected-key file retain identical hashes across actual uninstall/reinstall. Reopening that separate fixture workspace after reinstall was not run because the command runner denied its custom-environment launch.                                                                                |
| Ordinary installed shell startup, restart and profile persistence                            | Passed through observed Windows Explorer launch of the final installed executable: Backend Connected, default private workspace initially empty, capability gates off, accurate manual-update/private-build status, sidebar navigation, synthetic profile creation, graceful quit with all owned processes gone, and relaunch with the same profile retained. |
| Signatures and publication                                                                   | Executables are `NotSigned`; no public release or update publication was performed.                                                                                                                                                                                                                                                                           |

The full backend suite completed with no failed, errored or skipped cases.
Machine-readable totals and combined coverage are retained locally under ignored
`artifacts/private-alpha-v085-20261210/source-tests/summary.json` and
`coverage.json`. Ordinary installed startup, restart and synthetic-profile
persistence passed through Windows Explorer. The separate fixture's database/key
preservation across uninstall/reinstall also passed; reopening that fixture
workspace after reinstall was not run. Passing a packaged recovery protocol is
not evidence for every physical Windows interruption scenario.

## Artifact inventory

The built and delivered backend copies are byte-identical, as are the two worker
copies. Hashes below were read from the current artifact files. Installer and
desktop unsigned status are expected for this private evaluation build.

| Artifact                                                                                |       Bytes | SHA-256                                                            | Authenticode   |
| --------------------------------------------------------------------------------------- | ----------: | ------------------------------------------------------------------ | -------------- |
| `release/private-alpha/Job-Apply-Pro-Private-Alpha-0.85.0-alpha.1-x64.exe`              | 452,481,180 | `1C246570D7732E6E3D887D31133DC3FDFE8E4B35134B65CBBE2AA45820FC1AD1` | NotSigned      |
| `release/private-alpha/Job-Apply-Pro-Private-Alpha-0.85.0-alpha.1-x64.exe.blockmap`     |     450,538 | `5FEF51773DD3D152D896C528D4A3FF658EB473962C686C6157AC91F7CAA48D0F` | Not applicable |
| `apps/desktop/backend-dist/job-apply-pro-backend/job-apply-pro-backend.exe`             |  19,565,353 | `F570690F25096C46018A5FBE898EE12BB993339CD16B762008E4FD56A2194C4B` | NotSigned      |
| `apps/desktop/backend-dist/job-apply-pro-backend/job-apply-pro-browser-worker.exe`      |  19,565,353 | `E4EBA720D21820FAC4778E5F8A27FAA8AD34EDEC8FBAB6E2AB446BD7DA78335A` | NotSigned      |
| `release/private-alpha/win-unpacked/resources/backend/job-apply-pro-backend.exe`        |  19,565,353 | `F570690F25096C46018A5FBE898EE12BB993339CD16B762008E4FD56A2194C4B` | NotSigned      |
| `release/private-alpha/win-unpacked/resources/backend/job-apply-pro-browser-worker.exe` |  19,565,353 | `E4EBA720D21820FAC4778E5F8A27FAA8AD34EDEC8FBAB6E2AB446BD7DA78335A` | NotSigned      |
| `release/private-alpha/win-unpacked/Job Apply Pro Private Alpha.exe`                    | 240,377,856 | `3FDE6AC3A2A0D486B86FAA23F2DC53A644D883C9B0AACE583359C10987596679` | NotSigned      |
| `release/private-alpha/win-unpacked/resources/app.asar`                                 |  34,836,481 | `A334E7E649FEF6CC97C5E3A00BBD0130F9F9FBB4F0ACC9DDC0C9DE9CD82A7FAD` | Not applicable |

## Security and packaging findings

Production npm dependencies and the audited installed Python environment report
no known vulnerabilities. Python's unpublished local application distribution is
excluded from the public-package audit. One moderate development-only advisory
remains in the unused Squirrel/glob dependency path; it is retained explicitly
and is not represented as a completely clean full development audit. See
[dependency-security maintenance](../dependency-security.md) for the versions,
scope and mitigation details.

The release branch was pushed successfully. GitHub's push notice separately
reported 131 alerts on the repository's older default branch (3 critical,
58 high, 53 moderate and 17 low). This candidate has not been merged into that
branch; its current lockfile/environment audit results do not mean the default
branch's alerts have been resolved. Remote CI results are not claimed here.

Nineteen stale generated JavaScript files beside authored TypeScript sources
were quarantined so desktop tests and packaging resolve the intended current
source. They are ignored build byproducts; contract output belongs in `dist/`.

The browser build provisions and verifies a fresh full Chromium runtime, then
retains prior cache contents recoverably under ignored `artifacts/`. Both
backend smoke runs explicitly select the browser bundle they qualify instead of
using an unrelated workstation cache.

An initial packaged smoke failed during `SSLContext` initialization because the
build Python's adjacent `codex-rejected-cas.pem` rejection-policy data was absent
from the frozen runtime. The specification now includes that optional data in
the matching frozen standard-library location, preserving the existing
verification policy. The rebuilt built/delivered smokes passed; no certificate
verification bypass was used.

The actual per-user installation completed under
`%LOCALAPPDATA%\Programs\Job Apply Pro Private Alpha`. The installed local
workflow found issues in private-alpha navigation/update
status that were fixed before runtime commit `50f6af5` and the final artifact
inventory above. Current source and package results must not be confused with
those intermediate builds.

## Development-document synchronization

The connected Google development document now includes a native Heading 2
`v0.85 — Integrated Windows Private Alpha` section in 16 existing category tabs.
These sections cover architecture, service/desktop identifiers, packaging,
security, installed acceptance and remaining product/release work. Readback
verified each inserted section and preserved all previous text, all 100 tabs and
their names, parents, order and nesting. The other 84 tabs were unchanged.
Existing category tabs were reused because the document is already at its
100-tab limit.

## Evidence still required

A direct launch through the Codex host exposed an MSIX-virtualized AppData path,
which existing redirect safety rejected. Launching the final installed app by
double-clicking its executable in observed Windows Explorer passed normal
startup and restart with retained synthetic-profile readback. Settings sidebar
focus/scroll and candidate-profile navigation also worked, with all capabilities
off and accurate private-build/manual-update status. No runtime path protection
was weakened to accommodate the host's virtualized path.

The separate fixture workspace used for resume/backup tests retained identical
database/key hashes across uninstall/reinstall, but reopening that particular
workspace under the final package was not run because the command runner denied
the custom-environment launch. The ordinary default private-workspace pass and
fixture retention pass are distinct results.

The following acceptance work was not completed by the recorded local smoke:

- Applying a restore through the physical installed application and exercising
  the full installed recovery/interruption matrix.
- Windows sleep/resume, real network loss, database lock, write denial/storage
  pressure, broader notifications/Focus Assist and human accessibility checks.
- Signed installers, signed update/rollback, protected-release acceptance and
  public publication.
- Provider terms/account approval and current live search, application entry,
  fields, uploads, multiple pages, employer handoff and confirmation evidence.
- Any actual job application submission, mail send or calendar mutation.

The available private alpha can support controlled local evaluation within the
recorded boundaries. It does not complete the roadmap's pagination, broader
custom/repeated controls, full-posting handoff from recurring discovery,
unattended/restart operation, or communications-outcome work. Continue with the
separately authorized provider-readiness sequence after local qualification.
