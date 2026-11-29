# ADR-0095: Bounded browser launch and sanitized startup receipts

Status: Implemented; exact source and packaged qualification pending.

## Context

The worker client waits 75 seconds for a command while the delivered Playwright
runtime defaults to a 180-second browser launch. The failed synthetic Edge run
provided no response by the RPC deadline. Later direct-worker and packaged API
Edge probes passed; the original stalled phase remains unproven.

## Decision

Set browser launch to an explicit 30-second deadline, retaining the selected
engine and all existing browser policy checks. Navigation retains its existing
30-second deadline. This bounds the launch phase; it does not claim a hard
deadline for all startup phases or change the client's 75-second RPC budget.

Initialize Playwright inside the first start-session request so initialization
exceptions follow the existing JSON-lines error response path. A worker that is
only stopped never needs to start Playwright. Initial startup failures return a
fixed `BrowserStartupError` category; raw exception text does not cross the worker
or API boundary.

Persist a best-effort `startup-diagnostics.json` beside each session's existing
artifacts. It contains only a schema version, fixed phase and outcome enums,
and a fixed error category. It contains no exception text, URL, profile path,
environment values, page content, candidate information or tokens. It records
ACTIVE only after the first observation succeeds. Receipt write failures must
not mask the browser's actual result. Existing artifact-retention controls apply.

## Validation

Focused regressions cover initialization failure response, unchanged Edge channel,
explicit launch deadline, sanitized failure phase, successful observation ordering,
and best-effort receipt failure. Final release qualification must exercise Edge
through the packaged Electron path; a Chromium-only smoke does not qualify it.
