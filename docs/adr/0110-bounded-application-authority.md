# ADR 0110: Bounded authority for one reviewed application

Status: Accepted
Date: 2026-11-05

## Decision

A ready application may receive an explicit native desktop authorization. This is not a search policy, a destination binding, or final-submission permission. It binds exactly one candidate, application, job, workflow, browser run, session, worker/account context, HTTPS origin and current URL fingerprint. The selected immutable resume version and SHA-256, current source/readiness/evidence fingerprints, existing approved answer identities and revisions, and any existing reviewed employer binding identity and revision are pinned in encrypted authority context. A destination binding must already be active; authorization never fabricates or approves one.

DRAFT and ACTIVE candidate profiles are eligible only after complete READY evidence and explicit application authorization. Archived candidates are forbidden. Answer pins require reviewed or promoted application-specific answers, allowed application reuse and current approved source claims/library evidence. The driver uses only exact canonical aliases or exact normalized questions, never fuzzy confidence or invented answers.

Authority expires within seven days. Hard maxima are 100 effects, 20 navigation effects and 3600 seconds. Backend defaults are 40/10/600. The desktop defaults to 40 effects, zero navigation effects, 600 seconds and 60 minutes of validity so navigation requires the user to choose a positive budget. The production driver supports exact reviewed answers, a pinned immutable resume attached to an exact supported native resume input, and supported non-final Next controls. Each effect independently enforces the same source/account/document/answer pins, one-use runtime permits and budgets. Unknown uploads, cover letters without a supported mapping, custom controls and final submission remain on hold. A changed page or URL requires verified continuation evidence; a navigation budget does not make an unsupported control executable.

Each effect has one durable receipt UUID and an application-wide replay barrier. Admission and dispatch are separately fenced and recorded; a transport failure or uncertain result is not evidence that nothing happened. There are no automatic effect retries. Unknown questions, unreviewed claims, login, challenges, legal controls, secret or critically sensitive data, unsupported controls, changed URL/account/source/resume/answers/binding and uncertain outcomes stop the coordinator for review. Final submission is never included in this authority and remains a separate explicitly reviewed operation.

## Desktop boundary

The sandboxed renderer may request only exact application scope, a selected existing run, approved answer IDs, optional existing binding ID/revision, bounded numeric limits and a review correlation ID. It cannot supply authority fingerprints, final-submission permission or confirmation phrases. Main-process handlers enforce a live desktop main-frame sender, strict input schemas, fresh backend identity/evidence, exact returned scope and an application-wide busy lock shared by approve/run/revoke. Native dialogs identify the candidate, job, employer, origin, browser profile/run/session, URL/account fingerprints, immutable resume, approved answer fields/revisions, budgets, expiry and mandatory holds. Cancel is the default.

A new grant is saved only after native approval and a second exact-context read. Saving a grant never starts its coordinator. Running and revoking are separate explicit actions with native confirmation; runtime state and authority revision are rechecked after each modal. Candidate/application changes, disabling the panel, closing it or destroying/navigating the main frame invalidate pending review before dispatch. In-flight effects cannot be undone by closing the panel or revoking. Revocation fences new dispatch and remains available when readiness is stale. No mount or refresh performs browser effects.

Authority history and step receipts are read-only displays. Restore preserves historical authority/receipts without reactivating grants or removing replay protection. The UI never labels an attempted or held application as submitted, and returned reports with submitted=true are rejected.

## Verification

Synthetic tests cover cancellation defaults, exact scope and context mismatches, malformed budgets, main-frame/window guards, candidate changes during modals, modal-close cancellation, concurrent approve/run/revoke, expiry, stale evidence, existing-binding revision changes, changed approved answers, returned authority/report tampering, no implicit execution, read-only refresh/receipts and no uncertain retries. Desktop node/web and contracts typechecks, formatter/linter checks and adjacent employer/readiness tests accompany this boundary. No live application is sent and no execution feature flag is enabled by this change.
