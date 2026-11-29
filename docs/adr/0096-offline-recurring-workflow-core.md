# ADR 0096: Offline core for recurring workflow planning and run summaries

Status: Implemented and tested in an isolated source proposal; not integrated or activated.

## Requirement authority

The native **Job Apply Pro Documentation** document is
`1Bj4fmwiB6MdgJj160yAEiZMD67yfHDg0Ym0ap49LfTs`. Focused reads on 21 October
2026 returned the same revision as the complete 20 October capture:
`AHj4eMRxiYY5QYJ0XUcnD0kyB-eNkxY6qpCjJOxJPY3sPFIfMr-NY_rHhy5cW3CsbgZdq2m4JHGtaPluxYCHD3ViZP-F-qb65zGX5ZfrFQ`.

- Product Overview (`t.0`, indices 2581–3075) describes recurring job-search and
  application workflows on the user's computer, starting from the desktop, a
  command or an operating-system schedule.
- Development Roadmap (`t.1z16ivftixin`, indices 9044–9081) retains daily scheduling
  and run summaries in the first minimum viable product.
- Email, Calendar & Tracking (`t.vrupd43r5eg8`, indices 4587–4822) requires an
  end-of-run account of completed and unconfirmed applications, skipped jobs,
  errors, interventions, recruiter messages, interviews and user actions.
- Agentic Automation (`t.e28wxy3ls0xp`, indices 4924–5074 and 7936–8442) requires
  verification, bounded tasks and configured approval rules.
- Metrics, Reports & Portal Health (`t.zf99xofvmgjy`, indices 3378–3786) prohibits
  treating a click or HTTP success as confirmed submission and requires aware
  timestamps.

Interview scheduling, calendar follow-ups, backup schedules and periodic media
cleanup already exist. They do not establish recurring discovery/application
execution. A scoped review of the complete Python source and desktop main source
found no such runner. Existing communication `daily_summary` is on-demand and
cumulative; this proposal does not relabel it as daily application reporting.

## Decision and implemented scope

Keep scheduling business logic in the Python backend. Introduce new, currently
unwired domain/service modules rather than change the frozen 0.84 release.

`DailyWorkflowSchedule` is disabled by default. A separate repository-owned
`ProfileDispatchBudget` supplies one authoritative, revisioned policy per profile
and defaults to a zero dispatch cap. Schedules cannot set individual thresholds.
Missing budget policy prevents claiming or discovering a run. Reservation checks
the current budget revision; a concurrent policy change requires review before
any dispatch.
The pure planner requires an aware clock and valid IANA zone, supports explicit
weekdays and a bounded 0–7 day lookback, and returns at most one occurrence. A
missing spring-forward local time is skipped. An ambiguous fall-back time uses
its first instant. Catch-up selects only the most recent eligible occurrence;
there is no backlog replay. Occurrence identity binds schedule, profile and local
date, so editing the local hour or reaching the second fold does not create a
second same-day occurrence for that schedule.

A stored replay must match the requested occurrence identifier, profile,
schedule and local date before it can be returned. A mismatched ledger response
fails closed without displaying the foreign summary or calling discovery or
dispatch. Replay deliberately retains the original result after same-day hour
or time-zone policy edits; current wall-clock policy fields do not replace the
original occurrence's recorded timing.

The offline coordinator accepts only the internal `OFFLINE_FIXTURE` executor
contract. It registers no timer, OS task, provider, API endpoint or background
loop. The marker is an internal dependency-injection seam, not a network or
security boundary for arbitrary Python implementations.

Before discovery it claims the occurrence. Before dispatch it atomically reserves
the canonical identity for the profile and consumes the configured UTC-day
budget. It never dispatches a rejected, unreviewed, foreign-profile, duplicate or
capped job. Discovery consumption is bounded even when a fixture ignores the
requested limit. Canonical identity is supplied by the existing normalization
and deduplication boundary; this module does not replace that boundary with URL
or title matching.

Occurrence ownership and dispatch reservation are persistence protocols. The
only in-memory implementation lives in tests. Reservations apply across all
occurrences and schedules for the same profile and canonical identity. Daily
budget accounting explicitly uses UTC dates, separately from local cadence, so
different time-zone schedules cannot reset the same profile's budget.

An interrupted executor or invalid result keeps its reservation, stops the batch
and records uncertainty. Such a reservation is not released automatically on
the next day. A claimed occurrence with no committed completion also blocks
redispatch. Completion uses an ownership token. No retry-after-lease-expiry or
automatic reconciliation is provided.

## Reporting semantics

Run summaries distinguish reserved dispatches, observed attempts, independently
verified confirmations, observed unconfirmed submissions and unknown dispatches.
An exception after reservation does not prove an actual submission attempt or
confirmation. It consumes the budget and produces a required user action. A
confirmed fixture result requires both an observed attempt and a passed
verification signal. Error/uncertain results cannot be confirmed.

The daily event-summary function filters a profile's aware workflow events using
a half-open local-day window and counts unique workflows. A DST day can contain
23 or 25 hours. Attempts and confirmations are independent event-window counts:
a confirmation today can follow yesterday's attempt. An unverified confirmation
event is never counted. The run coordinator accepts explicit message/interview
context counts; no mailbox or calendar read is performed.

Run summaries also carry typed per-job notices for review, rejection, duplicates,
daily caps, uncertain dispatch, errors and interventions, with a bounded next-action
enum and workflow identifier. Durable evidence links, human-facing explanations,
message/interview details and reporting/UI integration remain necessary before
the full documented end-of-run summary can be considered delivered.

## Integration still required

This is useful offline execution and reporting code, not a completed recurring
automation feature. Before any production use:

1. Implement a database repository and Alembic migration with independently
   committed compare-and-set occurrence claims, unique profile/canonical-job
   reservations, and atomic shared budget accounting. Validate one authoritative
   profile budget policy across configured schedules.
2. Integrate the existing external-effect admission/fingerprint machinery and
   exact native approval policy. A fixture's `APPROVED` flag is not production
   approval evidence. Recheck immutable source, candidate, resume and workflow
   freshness immediately before each admitted action.
3. Add explicit reconciliation of uncertain ownership/reservations against
   authoritative effects evidence. Never blindly repeat a possibly completed
   application after a crash.
4. Bind confirmed/attempted reports to durable workflow verification events and
   provide time-windowed repository queries. Supply message/interview counts
   from authorized repositories without exposing private text to this module.
5. Add versioned API/TypeScript contracts, named preload calls and a usable
   scheduler UI. No cross-language wire contract is introduced by this isolated
   internal module, so current contracts remain unchanged.
6. Add opt-in lifecycle/OS integration with disabled defaults, timezone/catch-up
   explanations, pause/stop behavior, per-source limits/backoff, supervision,
   restart/crash/concurrency tests and truthful capability status.
7. Qualify an installed desktop and authorized provider path separately. The
   current fixture tests do not authorize or qualify live discovery, application
   submission, account grants, notifications or any schedule activation.

The original repository, release artifacts, pending r3 acceptance inputs and
user data remain unchanged. The proposal creates no persistent application
schema and writes no runtime database.
