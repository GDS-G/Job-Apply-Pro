import type { BrowserAuthorityContext, BrowserEngine } from "./index.js";
import type {
  CapturedSearchReviewResult,
  SearchPolicyReference,
  StoredAccountBinding,
  StoredSearchPolicy,
} from "./search-policy.js";

export type SearchExecutionState =
  | "PREPARED"
  | "OPENING"
  | "AWAITING_ACCOUNT"
  | "CAPTURING"
  | "COMPLETED"
  | "HELD"
  | "UNCERTAIN";
export interface SearchSessionScope {
  execution_id: string;
  profile_id: string;
  browser_session_id: string;
  policy: StoredSearchPolicy;
  account: StoredAccountBinding;
}
export interface SearchAccountReview {
  authority_context: BrowserAuthorityContext;
  source_url: string;
  page_fingerprint: string;
  page_title: string;
  observed_at: string;
  expires_at: string;
  review_fingerprint: string;
}
export interface LiveSearchResult {
  mode: "REVIEWED_SINGLE_PAGE";
  policy_id: string;
  policy_revision: number;
  account_binding_id: string;
  account_binding_revision: number;
  browser_session_id: string;
  browser_engine: BrowserEngine;
  browser_profile_name: string;
  source_url: string;
  page_fingerprint: string;
  captured_at: string;
  observation_sequence: number;
  authority_context: BrowserAuthorityContext;
  pages_observed: 1;
  listings: CapturedSearchReviewResult["listings"];
  truncated: boolean;
  holds: (
    "UNKNOWN_FILTER_EVIDENCE" | "PAGINATION_NOT_AUTHORIZED" | "RESULT_LIMIT"
  )[];
  applications_created: 0;
}
export interface SearchExecutionView {
  id: string;
  profile_id: string;
  revision: number;
  state: SearchExecutionState;
  scope: SearchSessionScope;
  open_review_fingerprint: string;
  expires_at: string;
  account_review: SearchAccountReview | null;
  result: LiveSearchResult | null;
  hold_reason: string | null;
  notice: string;
}
export interface SearchOpenApproval {
  expected_review_fingerprint: string;
  confirmation_phrase: "OPEN EXACT SAVED SEARCH";
}
export interface SearchAccountApproval {
  expected_review_fingerprint: string;
  confirmation_phrase: "CAPTURE REVIEWED SEARCH ACCOUNT";
}
export interface SearchExecutionApi {
  listSearchExecutions(profileId: string): Promise<SearchExecutionView[]>;
  previewSearchOpen(
    profileId: string,
    reference: SearchPolicyReference,
  ): Promise<SearchExecutionView>;
  openReviewedSearch(
    profileId: string,
    executionId: string,
    approval: SearchOpenApproval,
  ): Promise<SearchExecutionView>;
  previewSearchAccount(
    profileId: string,
    executionId: string,
  ): Promise<SearchExecutionView>;
  captureReviewedSearch(
    profileId: string,
    executionId: string,
    approval: SearchAccountApproval,
  ): Promise<SearchExecutionView>;
  closeSearchExecution(
    profileId: string,
    executionId: string,
  ): Promise<SearchExecutionView>;
}
export interface SearchExecutionDesktopApi {
  listSearchExecutions(profileId: string): Promise<SearchExecutionView[]>;
  reviewAndOpenSearch(
    profileId: string,
    reference: SearchPolicyReference,
  ): Promise<SearchExecutionView | null>;
  reviewAndCaptureSearch(
    profileId: string,
    executionId: string,
  ): Promise<SearchExecutionView | null>;
  closeSearchExecution(
    profileId: string,
    executionId: string,
  ): Promise<SearchExecutionView>;
  cancelSearchExecutionReview(profileId: string): Promise<void>;
}
