# ADR: Observed employer routes and shared full-application plans

Status: implemented as read-only preview contracts; no production enablement.

## Decision

Board applications that lead to employer/ATS sites are distinct from quick-apply flows.
The application-route preview reads a uniquely observed Apply anchor, binds its exact
source page and destination, and classifies all configured board hosts plus Greenhouse,
Workday, Taleo, and other company sites. It never grants origin authority, expands
redirects, or executes a browser action. The existing same-origin navigation route is
unchanged. Redacted query, fragment, credential, or download links fail closed because
current browser observations cannot prove their exact destination.

The full-application preview exposes one plan for native long-form controls across
configured providers. Greenhouse uses its existing form-contract assessment, including
its reviewed custom-widget behavior, rather than a second Greenhouse implementation.
Native fields, document uploads, next-stage navigation, manual intervention, and final
submission are separate actions. Empty or syntactically valid fields never supply an
answer; values still require candidate evidence, answer provenance and reviewed binding.
Unknown pages, challenges, duplicate controls, validation errors and unsafe controls hold.

## API and security

POST /portals/supervised/runs/{run_id}/links/{control_key}/application-route
POST /portals/supervised/runs/{run_id}/full-application/preview

Both accept expected_page_fingerprint and require a current captured user-takeover
session, unchanged URL/fingerprint, approved source origin and supervised portal policy.
Both are read-only and explicitly return false execution/navigation authority. No schema
migration is needed. Python response models and matching TypeScript contracts are added.

## Remaining execution work

This does not implement employer redirect admission, live provider validation, generic
ATS navigation/upload execution, application identity propagation across domains, or
an autonomous driver. Existing generic reviewed field execution and dedicated Greenhouse
upload/navigation remain available under their existing gates. Production flags and
submission controls remain unchanged. Greenhouse reviewed launch still requires its
source-bound readiness chain. These limitations must not be described as complete
provider autonomy or successful applications.

## Verification

Sanitized unit/service/API tests cover host matching, strict URLs, stripped components,
unsafe/ambiguous links, stale observations, exact origins, challenges, field/upload/next/
submission separation, shared Greenhouse planning, and no action/origin mutation.

## Real-page inference follow-up

The browser reports UNKNOWN when a real site omits the fixture-only data-page-type tag.
A shared helper now infers nonterminal form stages from visible application headings,
recognized native fields, and unique exact forward controls. Body copy alone cannot
establish a stage; confirmation is never inferred. Greenhouse uses the same helper.
An already reviewed provider job-detail match may supply route-preview page metadata
only when portal and current fingerprint agree. Exact locator collisions, inexact
locators, hidden required fields, and optional legal/signature controls hold advancement.

## Common approved step execution

POST /applications/{application_id}/job-review/full-application/step dispatches exactly
one explicitly approved existing operation. It binds the application/workflow, portal,
current page, shared plan, exact control and existing approval. Native field steps use
ApplicationFieldExecutionService without rewriting its approval or answer. A previous
field attempt on that same run/binding/page, including an unverified result, blocks
resubmission pending reconciliation. Greenhouse field, upload and next-stage steps also
recheck the existing source-bound readiness chain. Upload/navigation use the existing
GreenhouseApplicationService, preserving document freshness, browser action journal,
postcondition verification and uncertainty handling. Final submission is not a step
kind. Other providers' generic upload/navigation remain unavailable. The response
requires a fresh capture and plan before another step; there is no autonomous loop.


## Exact-operation verification

FullApplicationStepResult includes operation_verified, defaulting false. Field results
must be verified and match the application, binding, run, session, portal, control and
before-page fingerprint, with a new execution ID. Greenhouse upload/navigation results
require exactly one newly appended verified step from this invocation, preserving all
prior evidence, matching the exact run/session/workflow/scope, next evidence sequence,
expected action kind and before/after page fingerprints. Missing, older, multiple or
mismatched evidence cannot authorize scheduler continuation. capture_required remains
true. Existing exact-control, document and postcondition checks run before this result.
