# ADR 0105: Explicit scheduled non-final step grants

## Authority and scope

Extends the recurring workflow requirement captured in ADR 0096 and durable admission in ADR 0098. Scheduling is not whole-application consent. A native confirmation may persist precisely one existing FullApplicationStepApproval, bound to a candidate, schedule revision, budget revision, saved job source review, application, browser run, page, plan and control. Expiry is aware and at most seven days. The fixed confirmation phrase is supplied only by the main-process confirmation flow; renderer data must not create approvals. Grants are immutable except monotonically revisioned revocation. No final-submission action is expressible.

An authenticated explicit run-due endpoint executes at most one granted step through the existing FullApplicationExecutionService. It does not cast the offline fixture executor, enable provider flags, register a timer, discover jobs, supply credentials, invent answers or submit applications. The offline configuration status continues to mean no unattended production scheduler. User-visible native grant and run-due controls are a separate, explicit capability.

## Persistence and concurrency

Migration 0032 adds scheduled_step_grants and scheduled_step_attempts. Parent restore integration treats both as protected exact-set history, including revoked and consumed authority. Grants contain references and approval metadata, not answer text, documents or credentials. Downgrade refuses any retained grant/attempt.

SQLite BEGIN IMMEDIATE atomically checks the current grant revision/expiry/revocation, enabled schedule revision, budget revision, saved application/profile/source, due occurrence, canonical reservation and bounded step history before committing a one-use attempt. Canonical identity hashes the existing normalized source/external_id unique key, not job title or caller-provided identity. Every first job reservation consumes the profile UTC-day budget and per-run job cap. A continuation uses the existing reservation only for the same application and occurrence; a different application, schedule/day or uncertain attempt cannot reuse it. Maximum 20 exact steps per application are admitted. Distinct field controls on the same structural page can continue, since field values are not part of the browser page fingerprint; same control/page is never retried.

A grant revocation and admission serialize. Revocation blocks future admission, but cannot retract an already admitted in-flight external effect. The existing native external-effect ledger remains the final authority for action verification. Unfinished admissions and uncertain results remain consumed indefinitely, never released by elapsed time, restart, budget changes or a second grant. There is no new reconciliation bypass.

## Execution and reporting

Current supervised state and the exact full-form assessment are checked before and after admission; login, CAPTCHA, MFA, assessment, legal, unknown or changed plans stop execution. The existing executor then rechecks its original exact binding/document/navigation approvals. No newly generated per-step approval substitutes for the stored native approval.

Reports retain grant and occurrence identities and ADMITTED, VERIFIED_CAPTURE_REQUIRED, UNCERTAIN or BLOCKED. Submission attempted/confirmed are always false because final submission is outside this capability. Successful field effects require the existing verified result, followed by capture and a newly confirmed grant for continuation. Upload/navigation/field verification uses the common executor operation_verified signal for this exact new native effect; an old successful page state or evidence cannot verify it. Production reports are never written as OfflineRunSummary fixtures; their recurring occurrence summary_json stays null and cannot be taken over by the offline runner.

## Remaining boundaries

No autonomous recurring discovery or whole-application policy is claimed. Expired grants and changed schedule/budget/source revisions require new explicit confirmation. A daily job reservation from an earlier occurrence remains blocked rather than silently resumed in a new occurrence. Navigation/upload verification, generic ATS execution and source-specific qualification remain subject to their existing capability gates. Tests use synthetic databases and mocked native effects only; no real application is transmitted during development.


## App-lifetime opt-in polling

An independent native-confirmed CAS toggle enables bounded polling every 30 seconds while the app is open. It starts disabled after every process restart. Configuration, grant creation, and existing offline policy enable flags never turn it on. Availability also requires existing supervised portal/field execution flags and a nonempty provider allowlist. No flags are modified.

The worker pages through at most 50 unconsumed grants per tick, checks due cadence and current policy revisions before constructing a browser-facing service, and opens a fresh session for each eligible grant. A polling revision check and durable admission serialize with disabling, so disabling immediately fences new admissions. In-flight effects drain normally and active_step_count remains visible; disabling cannot undo an admitted action. Shutdown waits for the current worker operation instead of cancelling native threads. Temporary failures yield a generic non-sensitive last_error and do not starve later grants. Admitted/uncertain attempts are excluded after restart.

Known unexecuted stale/intervention grants and expired grants retire with a visible typed retirement_reason and revision increment. User revocation records USER_REVOKED. Retirement requires no existing attempt, preventing a race from relabeling an in-flight effect. Legacy revoked grants without a reason remain valid history. Paused schedules, not-due cadences, changed budgets and exhausted daily caps do not trigger native actions or fabricated approval.
