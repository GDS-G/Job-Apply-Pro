import type {
  DailyWorkflowSchedule,
  OfflineRunSummary,
} from "./recurring-configuration.js";
import type { SearchSessionScope } from "./search-execution.js";
import type { CapturedSearchReviewResult } from "./search-policy.js";
export interface RecurringSearchCommand {
  source_execution_id: string;
  time_zone: string;
  hour: number;
  minute: number;
  weekdays: number[];
  expires_at: string;
  max_runs: number;
  max_results_per_run: number;
}
export interface RecurringSearchApproval {
  expected_revision: number;
  expected_review_fingerprint: string;
  confirmation_phrase: "ALLOW RECURRING READ ONLY SEARCH";
}
export interface RecurringSearchControl {
  expected_revision: number;
  action: "PAUSE" | "REVOKE";
}
export interface RecurringSearchGrant {
  id: string;
  profile_id: string;
  revision: number;
  state: "PREVIEW" | "ACTIVE" | "PAUSED" | "REVOKED" | "HELD" | "EXHAUSTED";
  source_execution_id: string;
  scope: SearchSessionScope;
  schedule: DailyWorkflowSchedule;
  account_context_fingerprint: string;
  candidate_fingerprint: string;
  runtime_epoch: string;
  review_fingerprint: string;
  created_at: string;
  review_expires_at: string;
  expires_at: string;
  max_runs: number;
  max_results_per_run: number;
  hold_reason: string | null;
  notice: string;
}
export interface RecurringSearchListing {
  evidence: CapturedSearchReviewResult["listings"][number]["evidence"];
  assessment: CapturedSearchReviewResult["listings"][number]["assessment"];
  canonical_identity: string;
  disposition: "NEW_ELIGIBLE" | "DUPLICATE" | "NO_MATCH" | "UNKNOWN";
}
export interface RecurringSearchOccurrence {
  id: string;
  grant_id: string;
  profile_id: string;
  occurrence: OfflineRunSummary["occurrence"];
  scope: SearchSessionScope;
  state: "CLAIMED" | "COMPLETED" | "HELD" | "UNCERTAIN";
  claimed_at: string;
  completed_at: string | null;
  listings: RecurringSearchListing[];
  page_fingerprint: string | null;
  truncated: boolean;
  hold_reason: string | null;
  applications_created: 0;
}
export interface RecurringSearchApi {
  listRecurringSearches(profileId: string): Promise<RecurringSearchGrant[]>;
  previewRecurringSearch(
    profileId: string,
    command: RecurringSearchCommand,
  ): Promise<RecurringSearchGrant>;
  approveRecurringSearch(
    profileId: string,
    grantId: string,
    approval: RecurringSearchApproval,
  ): Promise<RecurringSearchGrant>;
  controlRecurringSearch(
    profileId: string,
    grantId: string,
    command: RecurringSearchControl,
  ): Promise<RecurringSearchGrant>;
  listRecurringSearchOccurrences(
    profileId: string,
    grantId: string,
  ): Promise<RecurringSearchOccurrence[]>;
}
export interface RecurringSearchDesktopApi {
  listRecurringSearches(profileId: string): Promise<RecurringSearchGrant[]>;
  reviewRecurringSearch(
    profileId: string,
    command: RecurringSearchCommand,
  ): Promise<RecurringSearchGrant | null>;
  controlRecurringSearch(
    profileId: string,
    grantId: string,
    command: RecurringSearchControl,
  ): Promise<RecurringSearchGrant | null>;
  listRecurringSearchOccurrences(
    profileId: string,
    grantId: string,
  ): Promise<RecurringSearchOccurrence[]>;
  cancelRecurringSearchReview(profileId: string): Promise<void>;
}
