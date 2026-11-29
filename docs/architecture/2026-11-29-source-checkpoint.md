# Integrated local workflows source checkpoint

Recorded 2026-11-29 on branch `codex/complete-local-workflows-20261020`.
Implementation commit: `dcad2a2675973fc63cbe01869f0dae31573a90a3`.
Version metadata remains `0.84.0-alpha.1`; schema head is `20261108_0040`.

## Preserved implementation

This checkpoint preserves the integrated local work developed through November 8:
reviewed LinkedIn and board job imports, candidate profiles and readiness,
search policies and captured search review, recurring discovery and local
preparation, employer handoff, bounded application authority, field and page
continuation, scheduled application grants, separate final submission and
receipts, authenticated restore history, desktop contracts and panels, browser
packaging, and dependency-security maintenance. The associated ADRs and
architecture records are committed alongside the implementation.

The integration is preserved together because its backend migrations, service
contracts, preload bridge, native review handlers, renderer panels, and tests
depend on each other. Generated JavaScript beside the authored TypeScript
contracts is ignored; production contract output belongs in `dist/`. Runtime
databases, browser profiles, candidate documents, credentials, build artifacts,
and local model assets are excluded.

## Validation evidence

The full local audit completed on 2026-11-09, before this checkpoint:

- Backend: 3,359 tests passed; 88.57% coverage over 27,032 statements.
- Desktop: 1,089 tests passed; two package-only tests intentionally skipped.
- Strict Python typing: 373 source/test/helper files passed.
- Python lint and formatting: 415 files passed.
- Shared-contract and desktop TypeScript checks and the production Electron
  build passed.

That audit reported an enum-serialization warning in a recurring-search test and
a pytest cache-permission warning. Neither failed the suite.

The checkpoint pass on 2026-11-29 reran version consistency, Python lint and
formatting, workspace Prettier, oxlint, TypeScript checks, the five installed
dependency-security regression tests, and staged-diff whitespace checks. All
commands passed. Oxlint reported five existing warnings: four control-character
regular expressions and one `finally` control-flow warning. The full backend and
desktop suites were not repeated during the commit-only pass. The only new
repository changes in that pass are generated-file exclusion, patch whitespace
handling, removal of an extra ADR end-of-file blank line, and this record.
The README now links this checkpoint and labels the v0.82 package as historical.

The commit-candidate audit found no credential/private-key markers, personal test
account addresses, runtime databases, browser profiles, resumes, or model assets.
Imports and shared-contract references resolved, and all 40 migrations formed a
continuous chain.

## Release status

This is a source checkpoint. Automation, supervised portal operation, field
execution, and submission remain disabled by default. Portal definitions remain
production-disabled with empty live-validation lists.

The November 7 integration record describes a historical portable validation
package. It does not qualify the subsequent recurring-preparation changes. The
latest previously recorded NSIS installer is the unsigned v0.82 candidate; no new
installer, signed release, live-provider acceptance, or installed-Windows
qualification was produced by this checkpoint.

The older detailed README sections, user guide, production audit, build name, and Google development
document still need reconciliation with the expanded integrated source before a
release. Signing, signed update/rollback, current packaging, physical Windows
acceptance, and authorized provider testing remain open.

GitHub reported dependency alerts on the default branch during the source push.
This checkpoint does not claim a fresh advisory audit or resolution of those
alerts, and it does not merge the development branch into the default branch.
