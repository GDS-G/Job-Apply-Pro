import type { RecurringSearchListing } from "./recurring-search.js";

export interface RecurringPreparationCommand {
  occurrence_id: string;
  canonical_identity: string;
  expected_page_fingerprint: string;
}
export interface RecurringPreparation {
  id: string;
  profile_id: string;
  occurrence_id: string;
  grant_id: string;
  listing: RecurringSearchListing;
  source_fingerprint: string;
  created_at: string;
  state: "NEEDS_FULL_POSTING";
  applications_created: 0;
}
export interface RecurringPreparationView {
  preparation: RecurringPreparation;
  reviewed_workflow_id: string | null;
  notice: string;
}
export interface RecurringPreparationApi {
  listRecurringPreparations(
    profileId: string,
  ): Promise<RecurringPreparationView[]>;
  prepareRecurringListing(
    profileId: string,
    command: RecurringPreparationCommand,
  ): Promise<RecurringPreparationView>;
}
