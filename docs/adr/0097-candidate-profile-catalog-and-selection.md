# ADR 0097: Candidate profile catalog and explicit selection

Status: implemented in an isolated source proposal; release integration pending.

## Requirement and problem

The **Job Apply Pro Documentation**, **02 - Features & Requirements**, section 1,
requires one or more candidate profiles. The same document includes candidate
profile and document management in the desktop dashboard. The revision verified
on 21 October 2026 matches the complete 20 October capture.

The desktop previously replaced its only candidate creation form after the first
profile was active. Its Candidate profiles sidebar entry had no action. Candidate
selection was implicit in workflow selection, so a persisted candidate without a
workflow could not be rediscovered through the desktop.

## Decision

Expose `GET /api/v1/candidates` as a read-only catalog of `CandidateSummary` values
containing only `id` and `display_name`. The repository projects those two columns,
ordered by creation time descending and ID ascending, without loading or decrypting
contact data. The endpoint inherits the existing configured local-token middleware;
it changes neither token policy nor encryption configuration. No migration is needed.

Carry the summary type through the Python domain/service/repository protocol and
the TypeScript contract, backend client, fixed IPC channel and preload bridge.
The main-process client validates the summary shape and projects its two fields
before passing data to the renderer. It does not pass through extra response fields.

Make Candidate profiles an operable desktop section with a saved-profile selector,
an always-available new-profile action and the existing encrypted creation form.
The sidebar focuses this section. Cancelling or failing creation preserves the
current selection and its displayed evidence. Successful creation selects the new
candidate without selecting another candidate's workflow. Selecting a saved
candidate opens its first saved workflow when one exists; otherwise its workspace
has no selected application. Existing candidate histories and documents remain in
the backend.

## Selection and asynchronous state

`undefined` workflow selection means initial restoration, while `null` means a
deliberate profile-only workspace. Periodic refresh must preserve the latter.
Changing candidate context clears only ephemeral application/evidence views,
including answer drafts, field bindings and previews, document rankings, saved-job
review displays, transient challenge suggestions and ingestion warnings.

A context epoch invalidates catalog/workflow requests started before a candidate
change. A monotonic last-applied request sequence then prevents an older response
from replacing a newer completed response without discarding a valid slow result
merely because the next periodic poll has started. An older catalog cannot remove
a newly created candidate after switching away.
Profile-only knowledge loading and selected-workflow loading both discard late
responses after their context changes. Mutation controls prevent profile changes
while an existing mutation is in progress.

Background refresh errors are separate from operation errors. A successful poll
clears its own recovered read failure, while a failed profile creation remains
visible until dismissal or a new operation/context.

## Boundaries and validation

The renderer remains sandboxed and uses its typed preload bridge. No direct
database access, provider SDK call, account grant, native approval change,
submission or schedule activation is introduced.

Behavior checks cover first and second candidate creation, persisted candidates
without workflows, cancellation and failure, exact source/resume clearing and
restoration, delayed knowledge responses and a pre-create catalog/workflow response
arriving after a new candidate was selected. Backend tests cover catalog field
minimization, deterministic ordering, unreadable contact ciphertext and configured
token refusals. IPC/client tests check fixed-channel transport and field projection.

This proposal is separate from the frozen v0.84 release and its pending packaged
acceptance run. Source integration, applicable full checks, a new package and actual
desktop acceptance are required before claiming this UI is delivered.
