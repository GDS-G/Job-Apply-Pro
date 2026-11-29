# ADR 0106: Preserve scheduled-step authority and attempts during restore

Status: Accepted for schema 20261105_0032.

## Context

An older backup can revive a revoked exact-step grant or remove the durable record that an operation was admitted. Either change could repeat a data transmission after an uncertain result. The new scheduling tables therefore belong to the protected restore history, not ordinary recoverable configuration.

## Decision

Compile exact descriptors for scheduled_step_grants and scheduled_step_attempts. Treat both as history roots and exact sets: no row can disappear, appear only in the restored database, or change during forward restore. Preserve active, revoked, admitted, blocked, verified and uncertain states equally. Expiry is not permission to discard an authority record.

Read-only validation parses bounded typed grant/report payloads, verifies profile/schedule/application scope, current revision bounds, canonical source identity, maximum seven-day grant duration, UUID ownership and the matching occurrence/job reservation. It never grants permission, runs a step, opens a provider, changes status or resolves an uncertain outcome.

Schema 0030 and 0031 retain their existing historical interpretation with only their known later tables absent. Older supported empty schemas also explicitly exclude the new tables. Unknown, partial or contradictory schemas fail closed. The backup schema revision and compiled restore revision advance together.

## Validation

Synthetic tests verify complete-history admission, revocation preservation, consumption and uncertain-attempt retention in both restore directions, corrupt ownership/revisions/identity/expiry/reports, missing reservations, prior 0031 compatibility and byte-for-byte read-only inspection. Existing migration, recurring history and descriptor tests remain part of the regression gate.
