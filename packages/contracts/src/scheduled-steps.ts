import type { FullApplicationStepApproval } from "./full-application-execution.js";
import type { RecurringConfiguration } from "./recurring-configuration.js";
export interface ScheduledStepGrantRequest {
  id: string;
  profile_id: string;
  schedule_id: string;
  schedule_revision: number;
  budget_revision: number;
  source_review_fingerprint: string;
  approval: FullApplicationStepApproval;
  expires_at: string;
  confirmation_phrase: "AUTHORIZE THIS SCHEDULED STEP";
}
export interface ScheduledStepGrant {
  request: ScheduledStepGrantRequest;
  revision: number;
  revoked: boolean;
  retirement_reason?:
    | "USER_REVOKED"
    | "STALE_CONTEXT"
    | "INTERVENTION_REQUIRED"
    | "EXPIRED"
    | null;
  canonical_identity: string;
  issued_at: string;
}
export interface ScheduledStepCommand {
  grant_id: string;
  expected_revision: number;
}
export interface ScheduledStepReport {
  grant_id: string;
  occurrence_id: string;
  status: "ADMITTED" | "VERIFIED_CAPTURE_REQUIRED" | "UNCERTAIN" | "BLOCKED";
  submission_attempted: false;
  submission_confirmed: false;
  observed_at: string;
}
export interface ScheduledStepContext {
  profile_id: string;
  source_review_fingerprint: string;
  configuration: RecurringConfiguration;
}

export interface ScheduledStepPollingStatus {
  enabled: boolean;
  revision: number;
  available: boolean;
  requires_open_app: true;
  final_submission_supported: false;
  active_step_count: number;
  last_error: string | null;
}
export interface ScheduledStepPollingUpdate {
  enabled: boolean;
  expected_revision: number;
  confirmation_phrase:
    "ENABLE SCHEDULED STEP POLLING" | "DISABLE SCHEDULED STEP POLLING";
}
