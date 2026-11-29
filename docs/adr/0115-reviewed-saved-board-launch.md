# ADR 0115: Source-derived reviewed saved-board application launch

Status: Accepted for local implementation, 2026-11-05. Live production compatibility is not asserted.

## Context

Generic saved-board imports create an application workflow distinct from the original inspection workflow. A read-only board plan and a manually supplied start URL do not establish application ownership, current account authority, or permission to activate an apply control.

## Decision

Add an authenticated backend launch preview and execution route plus one native desktop review entrypoint. The renderer supplies only selected application/profile identities and a review cancellation identifier. The backend derives the exact saved board URL, provider job identifier, captured browser profile, current account proof, reviewed requirements/qualification, claims fingerprint and immutable resume version/hash. Existing readiness verification includes actual encrypted source/document bytes. URL query identifiers are preserved; title text is never identity evidence.

For a separately owned saved import, the first native confirmation explicitly stops the original inspection browser and opens the same saved job under the application workflow using that exact existing browser profile. A durable application-scoped external-effects claim is committed before stopping or opening anything. The source record and saved capture remain inspection-owned and immutable. Reopened account, source content, origin and readiness must still match before the opening is confirmed. A changed account or uncertain outcome is fenced rather than retried.

A second native confirmation authorizes one unique same-board non-final apply control. Already application-owned captures use this step directly. A purpose-specific runtime operation permit binds the exact action, application, run, page, account, profile and readiness. The worker re-observes immediately before dispatch. APPLICATION_STARTED requires a changed same-origin page with the same exact provider job identity, a recognized non-final application form, and unchanged browser/account context. Challenges, legal controls, missing identity, unknown destinations, one-click submit, ambiguous controls and unverified transitions fail closed. Employer hrefs retain the existing opaque private handoff path; this route adds no origins.

Existing one-use runtime effects and confirmed worker receipts protect clicks. Lost responses never trigger an automatic repeat. Opening claims use one stable key per application; interrupted opening remains fenced. A confirmed existing form can be inspected again without a second launch mutation. Native and renderer request locks, default Cancel, selection-change/unmount cancellation, and pre/post-dialog scope checks protect UI races but are not substitutes for durable admission.

## Boundaries and consequences

No schema addition is required. This path does not authorize field entry, upload, attestation or final submission. Normal non-final continuation and separate final review retain their existing authority boundaries. Browser and execution flags remain unchanged and off in the installed configuration. Production sites are never contacted by the tests. Headless proof uses loopback-hosted fixture bytes intercepted at synthetic supported-board URLs, including query-based identities; no provider request reaches the network.

A profile whose account storage changes during reopening or action cannot proceed under the stale review. Missing or multiple owned browser sessions and unresolved effects require inspection rather than automatic recovery or opening another browser. A stopped source cannot be silently resurrected from an obsolete account snapshot.
