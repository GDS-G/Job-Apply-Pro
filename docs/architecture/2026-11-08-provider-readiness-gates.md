# Provider account-test readiness gates

This is an engineering checklist, not a declaration that a live provider works.

## Required sequence for each provider

LinkedIn, Indeed, Dice, CareerBuilder, Glassdoor, Monster and ZipRecruiter must each retain separate evidence. Workday, Taleo, Greenhouse and individual employer sites require their own observed handoff and form evidence.

1. Verify the packaged backend, bundled browser and native review boundaries in a disposable workspace before requesting account access.
2. Obtain an explicit provider setup review for the intended candidate and isolated app browser profile. Request sign-in only when the observed page requires it. An open request or closed setup window is not proof of login.
3. Verify current search identity and account binding. Capture one bounded results page. Unknown filters remain unknown; do not infer eligibility from missing fields.
4. Prepare an eligible listing locally with its candidate and immutable occurrence provenance. A listing snippet is not a full posting and does not confer application authority.
5. Review the full current posting, employer, job identity and document/answer pins before application launch. Test quick and full/non-easy entry separately.
6. Verify ordinary field filling, resume upload, multi-page navigation and employer handoff against the actual current page. Cross-origin authentication or employer access needs its separately reviewed exact scope.
7. Stop before final submission in validation. Submission is not a test action; it requires its separate real-application review.
8. Exercise cancel, duplicate click, changed page, expired review, restart and uncertain-response holds. Never replay an uncertain external action.

## Availability limits

The app-open recurring search worker is not a Windows background service. Discovery does not grant permission to apply to newly found jobs. Production capability switches and account access are separate from successful local tests. Record what passed, failed, is unsupported and was not run for each provider instead of reporting a single multi-provider readiness flag.

## November 8 coverage work

The real Chromium launch/replay fixture now includes all seven boards. It intercepts every page request to synthetic loopback content; it does not contact providers. Quick and full entry-control variants are checked independently. These checks qualify the internal launch machinery, not current live markup or end-to-end provider application success.

## November 8 validation results

- Seven quick-entry and seven full-entry real Chromium fixtures passed, including one-use launch and replay blocking. Related board application and adapter suites passed (pytest exit 0).
- Provider setup, provider profile binding, full-application execution, final-submission and native application runtime suites passed (pytest exit 0). These are synthetic tests, not real account qualification.
- Updated browser test passed Ruff lint/format and source-resolved mypy. The first isolated mypy invocation omitted source search paths and reported untyped installed imports; rerunning with backend/src and backend/tests resolved it without code suppression.
- Existing SQLAlchemy Row._tuple deprecation warnings remain; no failing test was observed.
- Full aggregate and packaged checks must be repeated after the in-progress preparation-queue integration. November 7 aggregate results are a previous baseline, not a pass for unfinished November 8 changes.
