# ADR-0102: Bounded multi-board observation plans

- Status: Accepted for local development, not production enablement
- Date: 2026-11-05

## Context

The product has always targeted multiple boards and full employer applications. The catalog lists LinkedIn, Indeed, Dice, CareerBuilder, Monster, Glassdoor and ZipRecruiter, but generic brand/text fingerprints are not executable provider adapters. Live browser observations normally have page type `UNKNOWN`; relying on a fixture-only body `data-page-type` would not recognize those pages.

This change supplies a deterministic, network-inert planning boundary for all seven boards. It does not complete autonomous application execution. Production flags, origin permissions, the effect ledger, final submission policy and confirmation requirements remain unchanged.

## Decision

`portals.board_adapters.BoardAdapter(portal)` provides:

- `identify_job(url)`: HTTPS, exact supported host and bounded provider job identifier. Accepted shapes are LinkedIn `/jobs/view/<numeric id>`, Indeed `/viewjob?jk=<16 hex>`, Dice `/job-detail/<UUID>`, CareerBuilder `/job/<J-prefixed id>`, Monster `/job-openings/<slug>--<UUID>`, Glassdoor `/job-listing/<slug>?jl=<numeric id>`, and ZipRecruiter `/jobs/<company>/<slug>?jid=<hex id>`. These are conservative input contracts exercised by sanitized fixtures, not claims that every current provider URL has this shape.
- `extract_posting(observation)`: one complete runtime-parsed JobPosting, one matching visible H1 and matching canonical source identity. Incomplete or ambiguous evidence cannot become an importable posting. It does not infer qualification, requirements, answers or permission.
- `assess(observation, expected_job=None)`: a fingerprinted `BoardAdapterAssessment` with exact source origin, job identity, stage, disposition, observed launch control keys, and optional form plan. It understands `UNKNOWN` page types using observed headings and controls. Page type alone does not grant execution authority.

Launch plans distinguish quick-apply, full board-hosted application and employer handoff. Visible one-click apply is a final-submission gate, not a navigation action. For links, the exact observed resolved href must be present and safe. For buttons, destination remains unknown and requires post-action observation before routing. Unknown button destinations do not grant origin access.

Form plans report exact field, upload, navigation, submission and intervention control keys. Required fields must have native validity evidence before reviewed advancement is considered ready. Hidden required fields, ambiguous locators, legal attestations, unsupported custom widgets, unavailable controls, validation errors, duplicate navigation and duplicate submit controls fail closed. The plan never supplies applicant values, clicks controls or claims submission approval.

Login, MFA, CAPTCHA and assessment observations stop ordinary planning. Confirmation language produces `CONFIRMATION_UNVERIFIED`, never success. Final submission remains behind the existing separate authority and exact-evidence contracts. No policy relaxation, challenge bypass, live application or credential handling is introduced.

Every assessment fingerprint binds its selected plan and the full bounded observed control inventory, validation errors, job identity and page fingerprint. It must be recomputed server-side on the current observation. Never accept a client-supplied assessment as authority.

## Integration contract

1. The authenticated read-only `GET /api/v1/portals/supervised/runs/{run_id}/board-assessment` calls `review_board_assessment`. It returns `SupervisedBoardAssessment`, binding run ID, browser session ID and the assessment into a review fingerprint. It re-observes only the exact captured user-takeover session, rejecting changed workflow, URL, origin boundary, page fingerprint, terminal state or uncertain submission. It does not resume, save, navigate, fill or submit.
2. Invoke `BoardAdapter(run.portal).assess(current_observation)` for portals in `SUPPORTED_BOARDS`. Keep the actual observation intact; do not rewrite its page type to manufacture evidence. Project the resulting stage/disposition into the supervised workflow UI and scheduler separately.
3. For an employer launch candidate, pass the unchanged observation and `launch_routes[n].control_key` to `portals.application_routing.resolve_application_route`. That router re-reads the link and determines the destination portal and approval needs. Neither component adds an allowed origin.
4. Use the existing candidate-evidence, document-selection, field-binding, durable-effect and review/approval services before any mutation. Each step needs a fresh observation and fingerprint. Do not run a loop that blindly clicks every field or Next button in this assessment.
5. Feed a verified employer destination into the full-application service, not the originating board adapter. Retain job/application provenance across that transition.
6. Keep production disabled until authorized live provider validation and end-to-end execution tests pass. `production_validated` and `submission_authorized` are fixed false in these plan models.

The runtime JSON-LD parser originally rejected every query-bearing URL. ADR-0101 adds narrowly accepted public identity queries for Indeed, Glassdoor and ZipRecruiter. The integration tests here exercise that actual parser rather than constructing only synthetic posting objects. No arbitrary query or token preservation is requested.

## Remaining execution gaps

- No reviewed board launch, fill, upload or multi-page executor is added by this change. The existing supervised execution and field admission paths still need provider-aware wiring and postconditions.
- A prior expected job cannot bind a new SmartApply form that exposes no job identity. Such a form remains unsupported until runtime capture and a trusted transition supply a verified job-binding contract.
- Observed link normalization strips query values. Query-bearing application links therefore remain unsupported unless a separate narrowly scoped capture/review contract preserves the exact destination. Never reconstruct those URLs from text or guess redirect parameters.
- Provider localization, unsupported URL variations, embedded/iframe forms and custom widgets need captured fixtures and explicit contracts. Unknown observations remain unsupported.
- Read-only identity/posting extraction is not application readiness. No live compatibility or successful application is claimed.

## Verification

97 sanitized board-adapter tests and 32 supervised-assessment service/API tests pass. The combined adapter, assessment, catalog, structured-posting, supervised-execution and link-navigation API regression set passes 202 tests. Focused coverage is 97% across 344 statements. Ruff lint/format and strict mypy pass for the changed Python modules and test modules. Matching TypeScript contracts type-check and build successfully, with new contract formatting checked. Tests cover seven providers, runtime parser-to-adapter identity, multi-stage plans, exact observed routes, source changes, ambiguous and hidden controls, redacted destinations, protective stops, one-click submission gates, and unchanged disabled catalog flags.

No live website was visited, no application submitted, and no production setting changed by these tests. A full repository test/build run remains the integrator's responsibility after wiring.