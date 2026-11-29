# ADR 0101: Public board identity queries in structured metadata

Status: Implemented; local fixture qualification only.

## Decision

The structured JobPosting parser previously rejected every query component. That
prevented real Indeed, Glassdoor and ZipRecruiter canonical job URLs from reaching
their adapters, even when adapter fixtures constructed those records directly.

Retain the default query rejection, with three narrow HTTPS exceptions:

- indeed.com and www.indeed.com, /viewjob, exactly jk plus a 16-hex job identifier.
- glassdoor.com and www.glassdoor.com, /job-listing/<slug>.htm, exactly jl plus
  6-20 decimal digits.
- ziprecruiter.com and www.ziprecruiter.com, /jobs/<company>/<slug>, exactly jid
  plus a 16-64 hex job identifier.

Only the raw query can match. Additional keys, duplicate keys, percent-encoded
keys or values, empty trailing query components, fragments, credentials and
nondefault ports remain rejected. No network fetch occurs. The accepted value is
public job identity evidence, not browser navigation or data-sharing authority.
This does not change the separate observed-link redaction or execution policy.

The rest of ADR 0093 remains in force. Adapter identity, visible title and page
freshness checks are still required, and parser success is not proof that a
provider is live-qualified. Runtime-parser fixtures cover accepted public keys
and rejected credential/tracking/host/path substitutions.
