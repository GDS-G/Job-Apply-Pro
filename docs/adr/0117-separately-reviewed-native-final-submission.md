# 0117: Separately reviewed native final submission

Accepted, 2026-11-07.

Multi-page application authority and recurring grants never imply final submission.
A separate native confirmation reviews the exact candidate, employer/job identity,
destination and signed-in account fingerprints, selected immutable document, every
saved application answer, and current visible summary. Revalidate the summary,
answer revisions, readiness, source, account, destination binding, native control
and browser context before dispatch. Hidden required fields, ambiguous controls,
validation errors, challenges, legal attestations and absent summary evidence fail
closed. No provider capability flag is enabled by this change.

Admission is encrypted and committed before browser resume. Unique application and
candidate/job keys are permanent replay barriers across new runs, fresh approvals,
restart, timeouts and uncertain outcomes. The runtime additionally requires its
private FINAL_SUBMISSION permit and one-use confirmed-operation evidence.

Confirmation requires changed page evidence from the same account, browser and
origin, exact structured employer/title/job identity, explicit submitted language,
and exactly one application receipt/reference number. Bare thank-you text is not
proof. No retry occurs after admission. Read-only reconciliation may verify a later
receipt only against the exact previously returned/stored browser action; a crash
without such linkage remains unproven and does not restore submission authority.
Reconciliation never resumes the browser or clears its independent uncertainty.

Schema 0037 stores authenticated event history. Downgrade refuses populated
history. Forward restore retains the entire receipt set, authenticates headers and
scope, validates confirmed evidence against admitted actions, and cannot roll back
the one-use barrier. Native confirmation defaults to Cancel. Renderer requests
carry identifiers, not raw submit commands; dismissal or candidate changes revoke
the pending native review before dispatch. Existing real-site/provider validation
remains required before enabling production execution.
