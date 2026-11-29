# ADR 0104: Recognize native provider pages without fixture attributes

Status: Accepted for bounded observation and supervised classification.

## Context

Production pages do not expose the application's synthetic `data-page-type` fixture attributes. Prior classification therefore left captured real pages UNKNOWN even when provider identity, job identity and usable native controls were present.

## Decision

For UNKNOWN observations, classify the seven configured job boards through their source-exact BoardAdapter assessment. Recognize the supported employer application stages with the shared conservative heading and exact-control inference helper. Continue using the existing catalog for explicitly tagged contracts and unsupported observations. Preserve exact page fingerprints, all source and current-session checks, and existing provider admission gates.

Login, MFA, CAPTCHA, assessments and legal attestations remain explicit intervention states. Never infer submission confirmation from a title or arbitrary text. Classification does not itself navigate, fill, upload, submit, approve a field, change an allowlist or enable a production provider. The existing precise operation review and verification remain mandatory.

## Validation

Sanitized seven-board and four-employer observations cover classification, required interventions, explicit-contract preservation and foreign-origin rejection. Chromium local-only fixture pages verify that real native markup produces the expected control evidence without application-only page tags. Duplicate controls and apparent confirmation copy fail closed.
