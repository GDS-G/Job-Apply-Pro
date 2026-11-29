import type { BrowserEngine, PortalKind } from "./index.js";

export interface ProviderAccountBinding {
  id: string;
  profile_id: string;
  portal: PortalKind;
  browser_engine: BrowserEngine;
  browser_profile_name: string;
  allowed_origins: string[];
  enabled: boolean;
}
export interface SearchFilters {
  titles: string[];
  employers: string[];
  locations: string[];
  required_keywords: string[];
  excluded_keywords: string[];
  remote: boolean | null;
  minimum_compensation: number | null;
  maximum_posting_age_days: number | null;
  maximum_travel_percent: number | null;
  clearance: string | null;
  sponsorship: boolean | null;
  industry: string | null;
  seniority: string | null;
}
export interface SearchPolicy {
  id: string;
  profile_id: string;
  account_binding_id: string;
  account_binding_revision: number;
  portal: PortalKind;
  enabled: boolean;
  saved_search_url: string | null;
  greenhouse_board_token: string | null;
  max_pages: number;
  max_results: number;
  filters: SearchFilters;
}
export interface SearchPolicyReference {
  policy_id: string;
  revision: number;
}
export interface StoredAccountBinding {
  binding: ProviderAccountBinding;
  revision: number;
}
export interface StoredSearchPolicy {
  policy: SearchPolicy;
  revision: number;
}
export interface AccountBindingUpdate {
  binding: ProviderAccountBinding;
  expected_revision: number;
}
export interface SearchPolicyUpdate {
  policy: SearchPolicy;
  expected_revision: number;
}
export interface SearchConfiguration {
  bindings: StoredAccountBinding[];
  policies: StoredSearchPolicy[];
  execution_available: false;
}
export type FilterOutcome = "MATCH" | "NO_MATCH" | "UNKNOWN";
export interface SearchListingEvidence {
  portal: PortalKind;
  canonical_url: string;
  page_fingerprint: string;
  title: string | null;
  employer: string | null;
  location: string | null;
  remote: boolean | null;
  description: string | null;
}
export interface SearchFilterAssessment {
  outcome: FilterOutcome;
  fields: Record<string, FilterOutcome>;
  eligible: boolean;
}
export interface SearchConfigurationApi {
  reviewCapturedSearch(
    profileId: string,
    command: CapturedSearchReviewCommand,
  ): Promise<CapturedSearchReviewResult>;
  getSearchConfiguration(profileId: string): Promise<SearchConfiguration>;
  saveAccountBinding(
    profileId: string,
    command: AccountBindingUpdate,
  ): Promise<StoredAccountBinding>;
  saveSearchPolicy(
    profileId: string,
    command: SearchPolicyUpdate,
  ): Promise<StoredSearchPolicy>;
}

export interface SearchConfigurationDesktopApi {
  reviewCapturedSearch(
    profileId: string,
    command: CapturedSearchReviewCommand,
  ): Promise<CapturedSearchReviewResult>;
  getSearchConfiguration(profileId: string): Promise<SearchConfiguration>;
  saveAccountBinding(
    profileId: string,
    command: AccountBindingUpdate,
  ): Promise<StoredAccountBinding | null>;
  saveSearchPolicy(
    profileId: string,
    command: SearchPolicyUpdate,
  ): Promise<StoredSearchPolicy | null>;
  cancelSearchConfigurationReview(profileId: string): Promise<void>;
}

export interface CapturedSearchReviewCommand {
  reference: SearchPolicyReference;
  run_id: string;
  browser_session_id: string;
  page_fingerprint: string;
}
export interface CapturedSearchReviewResult {
  policy_id: string;
  policy_revision: number;
  pages_observed: number;
  listings: {
    evidence: SearchListingEvidence;
    assessment: SearchFilterAssessment;
  }[];
  truncated: boolean;
  mode: "CACHED_CAPTURE_ONLY";
  source_url: string;
  page_fingerprint: string;
  captured_at: string;
  navigation_performed: false;
  applications_created: 0;
}
