# ADR 0108: Candidate search policies and conservative observed filtering

Status: Accepted for configuration and bounded discovery integration; not live execution qualification.

Provider bindings pin candidate, portal, exact HTTPS origins and an existing browser engine/profile identity. The authenticated binding endpoint checks the existing browser profile catalog and refuses busy, retired, inconsistent or cleanup-pending profiles. Saving is configuration only and never creates sessions or enables automation.

Search policies are revisioned using SQLite immediate transactions and compare-and-swap. They pin the account binding revision and specify one saved-search URL or Greenhouse board token, bounded pages/results, and explicit filters. Binding changes invalidate previous policy pins. Schedule JSON can add policy ID/revision references; existing schedules remain compatible. Account and search tables participate in candidate retention/restore policy and must not restore stale execution authority.

The discovery coordinator is separate from OFFLINE_FIXTURE and requires an independently authorized observer supplied by production orchestration. No API route invokes it. It checks pins, browser lifecycle, exact origins, page identity, deduplication, pagination cycles, and bounds before consuming observed evidence. This does not qualify an adapter or authorize browser navigation. The caller owns any required execution grant and observation freshness.

Strict filters produce MATCH, NO_MATCH or UNKNOWN. Missing title/employer/location/description or remote evidence is unknown when required. Compensation, posting age, travel, clearance, sponsorship, industry and seniority remain explicitly unknown until qualified evidence adapters support them. Unknown results are never eligible. Remote is never inferred from title or arbitrary prose. Keywords are tested only against observed description text.

Schema: provider_account_bindings(id, profile_id FK candidate_profiles, revision, binding_json); candidate_search_policies(id, profile_id FK candidate_profiles, account_binding_id FK provider_account_bindings, revision, policy_json). Migration 0034 follows 0033 and refuses a downgrade with retained configuration.
