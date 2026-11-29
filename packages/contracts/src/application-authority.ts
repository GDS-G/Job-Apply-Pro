/** Exact local grant, never final-submission authority. */
export interface ApprovedAnswerPin {
  answer_id: string;
  revision: number;
  content_fingerprint: string;
  canonical_field: string;
  question_fingerprint: string;
}
export interface ApplicationAuthorityContext {
  application_id: string;
  profile_id: string;
  workflow_id: string;
  job_id: string;
  run_id: string;
  browser_session_id: string;
  portal: string;
  profile_name: string;
  engine: "chromium" | "chrome" | "msedge";
  origin: string;
  browser_context_id: string;
  account_context_fingerprint: string;
  current_url_fingerprint: string;
  source_fingerprint: string;
  readiness_fingerprint: string;
  evidence_fingerprint: string;
  document_version_id: string | null;
  document_sha256: string | null;
  destination_binding_id: string | null;
  destination_binding_revision: number | null;
  answers: ApprovedAnswerPin[];
}
export interface ApplicationAuthorizationRequest {
  expected_context_fingerprint: string;
  expires_at: string;
  max_steps: number;
  max_navigation_steps: number;
  max_run_seconds: number;
  final_submission: "SEPARATE_REVIEW_REQUIRED";
  confirmation_phrase: "AUTHORIZE THIS APPLICATION";
}
export interface ApplicationNavigationContinuation {
  prior_revision: number;
  receipt_id: string;
  browser_action_id: string;
  action_fingerprint: string;
  from_context_fingerprint: string;
  from_page_fingerprint: string;
  to_page_fingerprint: string;
  current_url_fingerprint: string;
  destination_binding_revision: number | null;
}
export interface ApplicationAuthorization {
  id: string;
  revision: number;
  status: "ACTIVE" | "REVOKED" | "COMPLETED";
  context: ApplicationAuthorityContext;
  /** Absent only on legacy payloads. Original context/request remain immutable. */
  continuations?: ApplicationNavigationContinuation[];
  request: ApplicationAuthorizationRequest;
  issued_at: string;
  updated_at: string;
}
export interface ApplicationAuthorityPreviewRequest {
  run_id: string;
  answer_ids: string[];
  destination_binding_id: string | null;
  destination_binding_revision: number | null;
}
export interface ApplicationAuthorityApproval extends ApplicationAuthorityPreviewRequest {
  authorization: ApplicationAuthorizationRequest;
}
export interface ApplicationStepPlan {
  action: "FIELD" | "DOCUMENT_UPLOAD" | "NAVIGATE";
  page_fingerprint: string;
  plan_fingerprint: string;
  control_key: string;
  answer_id: string | null;
  answer_revision: number | null;
  answer_fingerprint: string | null;
  binding_fingerprint: string | null;
  document_version_id: string | null;
  document_sha256: string | null;
}
export interface ApplicationStepReceipt {
  id: string;
  authorization_id: string;
  authorization_revision: number;
  sequence: number;
  plan: ApplicationStepPlan;
  context_fingerprint: string;
  state: "ADMITTED" | "DISPATCHING" | "VERIFIED" | "BLOCKED" | "UNCERTAIN";
  issued_at: string;
  updated_at: string;
  result_fingerprint: string | null;
}
export interface ApplicationRunReport {
  authorization_id: string;
  verified_steps: number;
  status: "REVIEW_REQUIRED" | "BLOCKED" | "UNCERTAIN" | "BUDGET_REACHED";
  reason: string;
  last_receipt_id: string | null;
  submitted: false;
}
export interface ApplicationAuthorityScope {
  application_id: string;
  profile_id: string;
}
export interface ApplicationAuthorityReview extends ApplicationAuthorityScope {
  review_id: string;
}
export interface ApplicationAuthorityApproveInput
  extends ApplicationAuthorityReview, ApplicationAuthorityPreviewRequest {
  expires_in_minutes: number;
  max_steps: number;
  max_navigation_steps: number;
  max_run_seconds: number;
}
export interface ApplicationAuthorityCommandInput extends ApplicationAuthorityReview {
  authorization_id: string;
  expected_revision: number;
}
export interface ApplicationAuthorityStepsInput extends ApplicationAuthorityScope {
  authorization_id: string;
}
