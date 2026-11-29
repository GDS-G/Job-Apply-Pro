# ADR-0107: Source-bound local imports for configured job boards

- Status: Accepted for local development
- Date: 2026-11-05

## Context

Board observation plans and job-detail extraction did not yet create the saved job, application and workflow records used by local requirements, qualification and resume review. Reusing generic text fields supplied by the renderer would lose the source/session binding and allow invented posting data.

The existing immutable source snapshot table and source/external-ID job uniqueness already support additional versioned source kinds. This change does not alter the database schema, migrations, historical source discriminators or grant canonical hashes.

## Decision

The authenticated generic board endpoints are:

- `GET /api/v1/portals/supervised/runs/{run_id}/board/saved-source`
- `POST /api/v1/portals/supervised/runs/{run_id}/board/import`

The POST accepts only profile, workflow and browser-session identifiers, the captured page fingerprint and the expected content fingerprint. It accepts no job title, description, employer, URL, source payload, capture timestamp or answers from the caller.

LinkedIn delegates to its existing reviewed-source service and repository. Its `linkedin-reviewed` discriminator, canonical identity, stored snapshot format and deduplicated workflow stay unchanged. The other configured boards use additive `indeed-reviewed`, `dice-reviewed`, `careerbuilder-reviewed`, `monster-reviewed`, `glassdoor-reviewed` and `ziprecruiter-reviewed` source kinds. Their `reviewed-board-source/1` payload records the provider, canonical job identity, exact structured posting content and hashes, plus source capture proof.

`BoardDiscoveryService` obtains a fresh source-bound `SupervisedBoardAssessment`. Only a job-detail assessment with one complete structured posting and matching job identity can become a preview. It verifies the run, profile/workflow owner, browser session, current URL and page fingerprint before and after review. Terminal or uncertain submissions cannot enter the flow. Current page failures and incomplete source evidence remain explicit conflicts, never partially filled posting records.

The assessment now exposes `captured_at` directly from `BrowserObservation.observed_at`. The supervised review fingerprint also binds that exact timestamp. No clock reading is used to backfill capture evidence. The saved capture records the run/workflow/session/page, actual timestamp, assessment fingerprint and supervised review fingerprint, with its own consistency hash. A separate content fingerprint excludes capture evidence so a fresh observation of identical content deduplicates without replacing the original immutable capture.

## Atomic local persistence

`BoardDiscoveryRepository` reuses the existing single-transaction source/application/workflow persistence. Before any new source record is written, it reserves the SQLite writer against the exact capture workflow/profile and reloads the persisted run and browser session. It checks their identity, portal, state, URL and origin boundary. It reparses the entire persisted observation, recomputes the board assessment and supervised review proof, and compares the exact timestamp, job identity and posting content against the reviewed source.

Imports create a real local `DEDUPLICATED` workflow and associated application, with qualification still unevaluated. The source/external-ID uniqueness and deterministic profile-scoped workflow ID arbitrate concurrent imports. Repeated identical imports return `EXISTING`; changed or corrupted saved content returns `SOURCE_CHANGED` without overwriting history. A stale caller preview returns `STALE_REVIEW` without creating source/application records. Failure rolls back the entire import.

No provider account data is changed. No candidate information, resume or answer is sent. No application is opened or submitted by these endpoints.

## Existing readiness integration

`REVIEWED_SOURCES` and `ReviewedJobSource` add the six versioned source kinds without changing old formats. The readiness repository validates the exact payload discriminator, canonical source identity, description/content/capture hashes and row fingerprint before returning a source. The unchanged readiness service then checks job-row agreement, produces exact source spans, and requires the existing reviewed requirements, locked candidate evidence, explicit qualification approval and immutable resume selection.

New generic source kinds do not grant permission to execute a portal action and are not accepted as Greenhouse launch authority. Browser execution, permitted data sharing, scheduling grants and final submission remain governed by their existing independent contracts.

## Verification

61 new source/import/API tests pass, with 97% focused statement coverage across the three new production modules. Tests exercise all six added source kinds through source preview, atomic import, requirements review, qualification approval and resume selection to `READY`; LinkedIn generic import reuses its existing saved record. They also cover authenticated APIs, renderer-data refusal, profile/session/page confusion, exact persisted capture revalidation, stale and changed content, original capture retention, concurrent same/cross-profile imports, rollback, malformed timestamps, and corrupted source/readiness evidence.

The earlier adjacent source/readiness regression suite passed 340 tests. The last expanded 342-test run was not retained; combined integration verification is required. Ruff, strict mypy and shared TypeScript type/build checks pass. A serialized plaintext source JSON round-trip is reinterpreted by the actual readiness repository without synthetic fields and preserves readiness; this is not a claim that a new full backup/restore cycle or full repository release validation was run here.

No schema migration is needed and no production flag or portal submission policy changed. Live-provider compatibility, cross-origin application launch and actual application execution remain separate gates.
