import type {
  ApplicationAuthorization,
  ApplicationRunReport,
} from "./application-authority.js";
import type {
  OfflineRunSummary,
  ProfileDispatchBudget,
  ScheduleConfiguration,
} from "./recurring-configuration.js";

export interface ScheduledApplicationPreviewRequest {
  schedule_id: string;
  authorization_id: string;
  expected_authorization_revision: number;
}
export interface ScheduledApplicationPreview {
  profile_id: string;
  application_id: string;
  schedule: ScheduleConfiguration;
  budget: ProfileDispatchBudget;
  occurrence: OfflineRunSummary["occurrence"];
  authorization: ApplicationAuthorization;
  canonical_identity: string;
  steps_fingerprint: string;
  runtime_epoch: string;
  requires_open_app: true;
  starts_once: true;
  final_submission_supported: false;
}
export interface ScheduledApplicationReview {
  preview: ScheduledApplicationPreview;
  review_fingerprint: string;
}
export interface ScheduledApplicationApproval extends ScheduledApplicationPreviewRequest {
  expected_review_fingerprint: string;
  confirmation_phrase: "AUTHORIZE THIS SCHEDULED APPLICATION";
}
export interface ScheduledApplicationGrant {
  id: string;
  revision: number;
  state:
    | "PENDING"
    | "ADMITTED"
    | "REVOKED"
    | "REVIEW_REQUIRED"
    | "BLOCKED"
    | "UNCERTAIN"
    | "BUDGET_REACHED";
  preview: ScheduledApplicationPreview;
  issued_at: string;
  updated_at: string;
  admission_id: string | null;
  current_runtime?: boolean;
  report: ApplicationRunReport | null;
  reason: string | null;
}
export interface ScheduledApplicationScope {
  profile_id: string;
  application_id: string;
}
export interface ScheduledApplicationReviewScope extends ScheduledApplicationScope {
  review_id: string;
}
export interface ScheduleApplicationInput
  extends ScheduledApplicationReviewScope, ScheduledApplicationPreviewRequest {}
export interface RevokeScheduledApplicationInput extends ScheduledApplicationReviewScope {
  grant_id: string;
  expected_revision: number;
}
export interface ScheduledApplicationsApi {
  listScheduledApplications(
    scope: ScheduledApplicationScope,
  ): Promise<ScheduledApplicationGrant[]>;
  approveScheduledApplication(
    input: ScheduleApplicationInput,
  ): Promise<ScheduledApplicationGrant | null>;
  revokeScheduledApplication(
    input: RevokeScheduledApplicationInput,
  ): Promise<ScheduledApplicationGrant | null>;
  cancelScheduledApplicationReview(
    input: ScheduledApplicationReviewScope,
  ): Promise<void>;
}
