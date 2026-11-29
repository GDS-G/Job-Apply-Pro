# Saved-board, scheduling and final-review integration validation

Date: 2026-11-07. Version: 0.84.0-alpha.1. This is a local unsigned validation build, not a live-provider qualification or production-readiness claim.

## Implemented and connected

- The reviewed saved-board launcher is integrated with the active source tree, browser runtime, backend API, native desktop review and renderer. It pins the reviewed posting, candidate, account, document and browser context; inspection and application runs have separate ownership.
- A schedule can invoke an existing approved application authorization once at its exact occurrence. The app-lifetime worker uses durable admission, shared canonical-job deduplication and budgets. Pause, revocation, expiry, restart and uncertainty retain their holds. Original step-worker bugs in per-candidate error isolation and fresh admission-time accounting are fixed.
- Final submission has a separate native review of exact answers, document, account, employer/job and visible summary. Admission is consumed before dispatch. Confirmed and uncertain outcomes block another submission and further application mutations. Read-only receipt reconciliation cannot repeat a submission.
- Migrations 0037 and 0038, authenticated history validation and exact-preservation restore tables cover final receipts and scheduled grants. Restore cannot revive a consumed grant or erase a terminal receipt.
- A packaged-UI check found a premature notification refresh during backend startup. Update-triggered notification reads now wait for authenticated backend readiness, with a lifecycle regression test and a successful automatic-refresh package check.
- The desktop banner now describes the actual integrated workflows rather than the old LinkedIn-only read-only milestone.

## Verification

- Desktop aggregate: 1,035 tests passed, 2 existing skips. Both main/preload and renderer TypeScript checks passed.
- Python strict type check: 348 source/test files passed. Ruff checks and formatting: all 388 files passed.
- Shared contracts built and formatting passed. Dependency-security regression: 5 tests passed.
- Scheduled continuation: 63 combined backend tests and 12 native/UI tests passed. A synthetic run crossed three native page transitions and completed six verified steps, then stopped at final review.
- Final-review and semantic restore: 36 backend tests passed. Native final IPC and renderer interruption/repeat coverage: 14 tests passed.
- Fresh PyInstaller backend smoke passed startup/migrations, image handling, cleanup, loopback browser/worker lifecycle, document/mail-attachment review, encrypted backup and offline restore.
- The standalone unsigned validation package has no configured update feed; its optional update check reports a nonblocking update error. No update download or installation occurs.
- The actual unsigned packaged desktop opened with its encrypted backend ready in a separate empty validation workspace. All seven checked launcher/scheduler/final-review preload methods were present, no renderer errors were observed, and all automation capabilities remained disabled. Hidden-window capture was inspected.
- Full backend regression/coverage: all 3,245 tests passed in eight durable batches. Combined coverage is 89% (26,048 statements, 2,936 missed), above the unchanged 80% threshold. The earlier monolithic run was interrupted by an executor reconnect; none of its partial results were needed for this completed gate.

## Provider and automation limits

The supported board adapter catalog includes LinkedIn, Indeed, Dice, CareerBuilder, Monster, Glassdoor and ZipRecruiter. The broader portal catalog also includes Greenhouse, Workday, Taleo and company-careers pages. Catalog membership and synthetic fixture success are not live-page validation.

No live provider accounts were accessed, applications submitted, or production provider flags enabled during this integration pass. The reviewed saved-board loopback fixtures exercised Dice, Indeed and Glassdoor. Other paths still need their own current-page evidence.

This application scheduler continues an already reviewed application. A separate recurring read-only saved-search feature was subsequently integrated; see `2026-11-07-recurring-read-only-search.md`. Discovery does not select and approve newly discovered applications. Neither worker runs as a Windows background service after the app closes or automatically resumes old authority after restart. Final submission remains separate. Unknown questions, login, challenges, changed identity, legal controls, unsupported navigation and uncertainty stop the run.

## Next validation gates

1. Completed: full backend regression and coverage, desktop aggregate, static checks, build and isolated package smoke. Repeat affected gates after subsequent changes.
2. Validate each current provider in the intended app-managed browser profile. Login is needed only when that provider reaches its sign-in boundary. Do not treat an unrelated browser login as validation of the app profile.
3. Record exact search/job identity, saved-job launch, resume upload, ordinary fields, multi-page navigation, employer handoff and pre-submission review for each applicable provider. Exercise quick and full/non-easy applications separately. Do not submit a live application merely as a test.
4. Keep discovered-job preparation, new-application authorization and fully unattended operation distinct from both recurring read-only searches and one-use scheduled continuation. Subsequent work must retain their separate authority boundaries.

## Local validation package

The fresh portable validation build is `release/validation-20261107-final/win-unpacked/Job Apply Pro.exe`. Its packaged backend is under `resources/backend/`. The old installed app and real user workspace were not replaced or migrated during validation. The test workspace was separate and empty. No Git commit, push, installer execution or publication was performed.
