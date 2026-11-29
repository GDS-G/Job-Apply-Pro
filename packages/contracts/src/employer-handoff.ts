/** Opaque evidence only. Neither this reference nor its origin grants permission. */
export interface BrowserObservedTarget {
  reference: string;
  origin: string;
  display_url: string;
  fingerprint: string;
  source_sequence: number;
}
export interface BrowserAuthorityContext {
  browser_context_id: string;
  account_context_fingerprint: string;
  current_url_fingerprint?: string | null;
}
export interface BrowserPrivateContext extends BrowserAuthorityContext {
  current_url_fingerprint: string;
  target_fingerprint: string;
}
export interface EmployerSourceContext {
  application_id: string;
  job_id: string;
  profile_id: string;
  workflow_id: string;
  source_workflow_id: string;
  source_run_id: string;
  source_session_id: string;
  source_fingerprint: string;
  readiness_fingerprint: string;
  claims_fingerprint: string;
  document_version_id: string;
  document_sha256: string;
}
export interface EmployerHandoffAdmission {
  id: string;
  context: EmployerSourceContext;
  target: BrowserObservedTarget;
  control_key: string;
  source_page_fingerprint: string;
  target_profile_name: string;
  review_fingerprint: string;
  state: "PREPARED" | "LAUNCHING" | "LAUNCHED" | "UNCERTAIN" | "REVOKED";
  target_session_id: string | null;
  created_at: string;
  updated_at: string;
  expires_at: string;
}
export interface EmployerHandoffApproval {
  expected_review_fingerprint: string;
  approved_target_origin: string;
  confirmation_phrase: "OPEN REVIEWED EMPLOYER DESTINATION";
}
export interface EmployerJobIdentity {
  evidence_kind: "STRUCTURED_POSTING" | "EXPLICIT_REVIEW";
  employer: string;
  title: string;
  job_identifier: string;
  evidence_fingerprint: string;
}
export interface EmployerBindingContinuation {
  prior_revision: number;
  browser_action_id: string;
  action_fingerprint: string;
  from_url_fingerprint: string;
  from_page_fingerprint: string;
}
export interface EmployerDestinationBinding {
  id: string;
  revision: number;
  status: "PREPARED" | "ACTIVE" | "REVOKED";
  admission_id: string;
  context: EmployerSourceContext;
  run_id: string;
  browser_session_id: string;
  continuation?: EmployerBindingContinuation | null;
  destination_origin: string;
  destination_url_fingerprint: string;
  destination_target_fingerprint: string;
  identity: EmployerJobIdentity;
  account_context_fingerprint: string;
  browser_context_id: string;
  observation_sequence: number;
  page_fingerprint: string;
  review_fingerprint: string;
  created_at: string;
  updated_at: string;
}
export interface EmployerBindingApproval {
  expected_revision: number;
  expected_review_fingerprint: string;
  confirmation_phrase: "BIND REVIEWED EMPLOYER JOB";
}
export interface EmployerBindingRevocation {
  expected_revision: number;
  confirmation_phrase: "REVOKE EMPLOYER JOB BINDING";
}

export interface EmployerHandoffPreviewRequest {
  run_id: string;
  control_key: string;
  expected_page_fingerprint: string;
}
export interface EmployerIdentityReviewRequest {
  run_id: string;
  expected_page_fingerprint: string;
  evidence_kind: "STRUCTURED_POSTING" | "EXPLICIT_REVIEW";
  employer: string;
  title: string;
  job_identifier: string;
}

export interface EmployerHandoffState {
  application_id: string;
  admissions: EmployerHandoffAdmission[];
  bindings: EmployerDestinationBinding[];
  read_only: true;
}

export interface EmployerNativeStepApproval {
  binding_id: string;
  expected_binding_revision: number;
  document_version_id?: string | null;
  document_sha256?: string | null;
  confirmation_phrase: "EXECUTE REVIEWED EMPLOYER STEP";
}

export interface EmployerNativeEffect {
  browser_action_id: string;
  browser_session_id: string;
  action_kind: "UPLOAD" | "CLICK";
  verification_kind: "FILE_INPUT_SHA256" | "APPLICATION_STAGE_ADVANCED";
  control_key: string;
  before_fingerprint: string;
  after_fingerprint: string;
  verified: boolean;
  error: string | null;
}
