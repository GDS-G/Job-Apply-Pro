# ADR 0098: Durable local admission for offline recurring workflow tests

Status: Isolated implementation under qualification. No production scheduler or
provider executor is connected.

## Requirement and boundary

This advances ADR 0096 toward the Google-document requirement for daily scheduling
and run summaries. The source document revision was independently rechecked by
the coordinator on 22 October 2026 and matches ADR 0096's capture. The change
retains the existing `OFFLINE_FIXTURE` coordinator boundary. A fixture's review
flag is not native approval and is not sufficient authority for real submission.

## Persistence and concurrency

Four additive Alembic-managed tables persist revisioned cadence policy, one
revisioned daily budget per profile, occurrence ownership/result, and dispatch
reservations. Configuration refers only to existing candidate identifiers and
cadence/budget metadata; no candidate contact/evidence content is decrypted.

The repository accepts a session factory and makes an independent committed
SQLite `BEGIN IMMEDIATE` transaction for each configuration change, occurrence
claim, dispatch reservation and completion. This serializes competing local
processes while the database constraints additionally enforce one schedule/local
day occurrence and one profile/canonical-job reservation across every day and
schedule. SQLite lock errors propagate; the repository does not secretly retry
uncertain work. Non-SQLite engines are explicitly unsupported until independently
qualified.

The owner token fences stale/foreign/completed occurrence writes. Configuration
and budget updates require the previous revision; a schedule cannot move to a
different profile. Claim checks the persisted enabled cadence; dispatch checks
that the schedule revision has not changed or paused since claiming and that the
budget revision remains current. The cap counts all reserved actions for the
profile's UTC day, including ones whose actual attempt is unknown. Native effect
admission remains a separate required boundary before any real executor.

Claims, canonical-job reservations and uncertain outcomes are never automatically
released after timeout, next day, restart, configuration edit or exception. A
completed summary replays without rediscovery/redispatch. An unfinished owner
remains blocked for explicit evidence-backed reconciliation. Reconciliation or
live retries are not implemented by this increment.

Occurrence and summary payloads are typed, profile/schedule/date scoped, aware
and bounded. Counters/notices are limited to the coordinator's bounded batch;
message/interview counts are explicit bounded metadata. No mailbox/calendar is
read. Reporting retains attempted, independently verified confirmed and uncertain
counts separately.

## History retention

Migration 0031 is additive and refuses downgrade if any new policy or history row
exists. Forward-restore's compiled schema, exact-set authority and root-history
policy must include all four tables; a backup lacking an existing reservation or
containing an old enabled policy must not revive dispatch authority. The previous
0030 schema remains explicitly interpretable with only these four tables absent.

## Remaining integration

No API, TypeScript/preload/renderer scheduler surface, timer, OS registration,
provider discovery, native approval, external-effect admission, real application
dispatch or credential/account grant is wired. Durable workflow-event report
queries and explicit uncertain-effect reconciliation remain required. This
increment's in-process SQLite/fixture tests are distinct from packaged desktop,
installation, restore CLI end-to-end and authorized live-provider qualification.

The coordinator must merge this reviewed proposal into a new staged source
identity and run affected/full backend checks. Original project source, frozen
release and production/user databases are unchanged by this proposal.
