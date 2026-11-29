import type { RecurringPreparationApi } from "./recurring-preparation.js";
export type * from "./recurring-preparation.js";
import type { ProviderSetupDesktopApi } from "./provider-setup.js";
export type * from "./provider-setup.js";
import type { RecurringSearchDesktopApi } from "./recurring-search.js";
export type * from "./recurring-search.js";
import type {
  FinalSubmissionPreview,
  FinalSubmissionResult,
  FinalSubmissionReviewInput,
  FinalSubmissionSubmitInput,
  FinalSubmissionReceiptInput,
} from "./final-submission.js";
import type { ScheduledApplicationsApi } from "./scheduled-applications.js";
import type {
  BoardApplicationReview,
  BoardApplicationResult,
} from "./board-application.js";
export * from "./board-application.js";
import type { FullApplicationStepResult } from "./full-application-execution.js";
import type { EmployerNativeStepInput } from "./employer-native-desktop.js";
export type { EmployerNativeStepInput } from "./employer-native-desktop.js";
import type {
  ApplicationAuthorityScope,
  ApplicationAuthorityReview,
  ApplicationAuthorityApproveInput,
  ApplicationAuthorityCommandInput,
  ApplicationAuthorityStepsInput,
  ApplicationAuthorization,
  ApplicationStepReceipt,
  ApplicationRunReport,
} from "./application-authority.js";
import type {
  EmployerHandoffState,
  EmployerDestinationBinding,
} from "./employer-handoff.js";
import type {
  EmployerOpenInput,
  EmployerLaunchResult,
  EmployerBindInput,
  EmployerRevokeInput,
} from "./employer-desktop.js";
import type {
  BoardSavedJobReview,
  BoardLocalSaveInput,
  BoardImportResult,
} from "./board-discovery.js";
import type {
  ScheduledStepPollingStatus,
  ScheduledStepGrant,
  ScheduledStepReport,
} from "./scheduled-steps.js";
export * from "./scheduled-steps.js";
import type {
  ApplicationRoute,
  FullApplicationAssessment,
} from "./application-routing.js";
import type { SupervisedBoardAssessment } from "./board-adapters.js";
import type { SearchExecutionDesktopApi } from "./search-execution.js";
import type { SearchConfigurationDesktopApi } from "./search-policy.js";
import type { RecurringConfigurationApi } from "./recurring-configuration.js";
export * from "./recurring-configuration.js";
import type { RuntimeCapabilityApi } from "./runtime-capabilities.js";
export * from "./runtime-capabilities.js";
type ConfigurationDesktopApi = RecurringConfigurationApi &
  SearchConfigurationDesktopApi &
  RuntimeCapabilityApi &
  SearchExecutionDesktopApi &
  RecurringSearchDesktopApi &
  RecurringPreparationApi &
  ProviderSetupDesktopApi;

export const buildInfo = {
  name: "Reviewed LinkedIn Saved Jobs and Readiness",
  version: "0.84.0-alpha.1",
  channel: "alpha",
} as const;

export const workflowStates = [
  "DISCOVERED",
  "DEDUPLICATED",
  "SCORED",
  "ELIGIBILITY_CHECKED",
  "DOCUMENTS_SELECTED",
  "APPLICATION_OPENED",
  "FORM_MAPPED",
  "ANSWERS_VALIDATED",
  "ASSESSMENT_PENDING",
  "ASSESSMENT_IN_PROGRESS",
  "ASSESSMENT_COMPLETED",
  "READY_TO_SUBMIT",
  "SUBMISSION_ATTEMPTED",
  "SUBMISSION_CONFIRMED",
  "TRACKING_ACTIVE",
  "CLOSED",
  "LOGIN_REQUIRED",
  "MFA_REQUIRED",
  "CAPTCHA_REQUIRED",
  "UNKNOWN_QUESTION",
  "SENSITIVE_FIELD",
  "ASSESSMENT_REQUIRED",
  "SITE_CHANGED",
  "SESSION_EXPIRED",
  "POLICY_REVIEW",
  "USER_TAKEOVER",
  "SUBMISSION_UNCERTAIN",
  "FAILED_RETRYABLE",
  "FAILED_TERMINAL",
] as const;

export type WorkflowState = (typeof workflowStates)[number];
export type VerificationResult =
  "NOT_REQUIRED" | "PASSED" | "FAILED" | "UNCERTAIN";

export type CandidateStatus = "DRAFT" | "ACTIVE" | "ARCHIVED";

export interface ContactDetails {
  full_name: string;
  email: string;
  phone?: string | null;
  address?: string | null;
}

export interface CandidateProfile {
  id: string;
  display_name: string;
  contact: ContactDetails;
  status: CandidateStatus;
  created_at: string;
  updated_at: string;
}

export interface CandidateSummary {
  id: string;
  display_name: string;
}

export interface Job {
  id: string;
  source: string;
  external_id: string;
  employer: string;
  title: string;
  location?: string | null;
  source_url?: string | null;
  description_hash: string;
  discovered_at: string;
}

export interface GreenhouseJobListInput {
  board_token: string;
}

export interface GreenhouseJobReviewInput extends GreenhouseJobListInput {
  posting_id: string;
}

export interface GreenhouseJobImportInput extends GreenhouseJobReviewInput {
  review_fingerprint: string;
  profile_id: string;
}

export interface GreenhouseJobSummary {
  posting_id: string;
  title: string;
  location: string | null;
  source_url: string | null;
  navigation_supported: boolean;
}

export interface GreenhouseJobList {
  board_token: string;
  board_name: string;
  fetched_at: string;
  jobs: GreenhouseJobSummary[];
  excluded_prospect_count: number;
}

export interface GreenhouseJobReview extends GreenhouseJobSummary {
  board_token: string;
  employer: string;
  description: string;
  api_url: string;
  reported_url: string;
  provider_updated_at: string | null;
  fetched_at: string;
  normalizer_version: string;
  review_fingerprint: string;
  qualification_status: "NOT_EVALUATED";
}

export interface LinkedInSavedJobReview {
  source_kind: "linkedin-reviewed";
  policy_version: "reviewed-linkedin-source/1";
  normalizer_version: "linkedin-job-posting-v1";
  external_id: string;
  title: string;
  employer: string;
  location: string | null;
  description: string;
  description_hash: string;
  source_url: string;
  content_fingerprint: string;
  capture: {
    run_id: string;
    workflow_id: string;
    browser_session_id: string;
    page_fingerprint: string;
    captured_at: string;
    review_fingerprint: string;
    identity_review_fingerprint: string;
  };
  qualification_status: "NOT_EVALUATED";
}
export interface LinkedInLocalSaveInput {
  run_id: string;
  workflow_id: string;
  profile_id: string;
  browser_session_id: string;
  page_fingerprint: string;
}
export type LinkedInJobImportInput = Omit<LinkedInLocalSaveInput, "run_id"> & {
  content_fingerprint: string;
};
export interface LinkedInImportResult {
  outcome: "IMPORTED" | "EXISTING" | "STALE_REVIEW" | "SOURCE_CHANGED";
  application: Application | null;
  job: Job | null;
  workflow: WorkflowRunSnapshot | null;
  notice: string;
}

export interface GreenhouseImportResult {
  outcome:
    | "IMPORTED"
    | "EXISTING"
    | "STALE_REVIEW"
    | "SOURCE_CHANGED"
    | "SOURCE_UNAVAILABLE";
  job: Job | null;
  workflow: WorkflowRunSnapshot | null;
  notice: string;
}

export type RequirementClassification = "MANDATORY" | "PREFERRED" | "AMBIGUOUS";
export type FindingStatus = "SUPPORTED" | "CONTRADICTED" | "UNKNOWN";
export interface SourceSpan {
  id: string;
  text: string;
}
export interface RequirementChoice {
  span_id: string;
  classification: RequirementClassification;
}
export interface RequirementsRequest {
  application_id: string;
  source_fingerprint: string;
  items: RequirementChoice[];
}
export interface ReviewedRequirement extends RequirementChoice {
  id: string;
  text: string;
}
export interface RequirementsPreview {
  application_id: string;
  job_id: string;
  source_fingerprint: string;
  requirements: ReviewedRequirement[];
  requirements_fingerprint: string;
  review_fingerprint: string;
  notice: string;
}
export interface RequirementsApproval extends RequirementsRequest {
  review_fingerprint: string;
  confirmation_phrase: string;
}
export interface RequirementsReview extends RequirementsPreview {
  id: string;
  revision: number;
  created_at: string;
}
export interface RequirementFinding {
  requirement_id: string;
  status: FindingStatus;
  claim_ids: string[];
}
export interface QualificationRequest {
  application_id: string;
  requirements_review_id: string;
  findings: RequirementFinding[];
}
export interface ReviewedFinding extends RequirementFinding {
  text: string;
  classification: RequirementClassification;
}
export interface QualificationPreview {
  application_id: string;
  requirements_review_id: string;
  requirements_fingerprint: string;
  candidate_fingerprint: string;
  policy_version: string;
  findings: ReviewedFinding[];
  mandatory_supported: number;
  mandatory_count: number;
  preferred_supported: number;
  preferred_count: number;
  coverage_score: number | null;
  evaluable: boolean;
  eligible: boolean;
  review_fingerprint: string;
  notice: string;
}
export interface QualificationApproval extends QualificationRequest {
  review_fingerprint: string;
  approve_eligibility: boolean;
  confirmation_phrase: string;
}
export interface QualificationReview extends QualificationPreview {
  id: string;
  revision: number;
  created_at: string;
  eligibility_approved: boolean;
}
export interface ReadinessSelectionPreview {
  selection: DocumentSelectionPreview;
  requirements_review_id: string;
  qualification_review_id: string;
  review_fingerprint: string;
  notice: string;
}
export interface ReadinessSelectionReview {
  id: string;
  revision: number;
  created_at: string;
  application_id: string;
  requirements_review_id: string;
  qualification_review_id: string;
  requirements_fingerprint: string;
  candidate_fingerprint: string;
  document_fingerprint: string;
  document_version_id: string;
  review_fingerprint: string;
  policy_version: string;
}
export interface JobReadinessSnapshot {
  application_id: string;
  job_id: string;
  profile_id: string;
  workflow_id: string;
  state: WorkflowState;
  supported: boolean;
  status:
    | "UNSUPPORTED"
    | "REQUIREMENTS_REVIEW"
    | "QUALIFICATION_REVIEW"
    | "ELIGIBILITY_REVIEW"
    | "RESUME_REVIEW"
    | "READY"
    | "STALE";
  source:
    GreenhouseJobReview | LinkedInSavedJobReview | BoardSavedJobReview | null;
  source_fingerprint: string | null;
  spans: SourceSpan[];
  evidence_claims: CandidateClaim[];
  requirements_review: RequirementsReview | null;
  qualification_review: QualificationReview | null;
  selection_review: ReadinessSelectionReview | null;
  allowed_actions: (
    "REVIEW_REQUIREMENTS" | "REVIEW_QUALIFICATION" | "SELECT_RESUME"
  )[];
  notice: string;
}
export interface GreenhouseApplicationLaunchPreview {
  application_id: string;
  workflow_id: string;
  profile_id: string;
  job_id: string;
  employer: string;
  title: string;
  start_url: string;
  start_origin: string;
  selected_document_version_id: string;
  source_fingerprint: string;
  requirements_review_id: string;
  qualification_review_id: string;
  selection_review_id: string;
  policy_version: string;
  review_fingerprint: string;
  notice: string;
}
export interface GreenhouseApplicationLaunchInput {
  application_id: string;
  review_fingerprint: string;
  profile_name: string;
  engine: BrowserEngine;
}
export interface GreenhouseApplicationLaunchApproval extends GreenhouseApplicationLaunchInput {
  confirmation_phrase: string;
}
export interface ReadinessRequirementsApprovalInput {
  input: RequirementsRequest;
  review_fingerprint: string;
}
export interface ReadinessQualificationApprovalInput {
  input: QualificationRequest;
  review_fingerprint: string;
  approve_eligibility: boolean;
}
export interface ReadinessResumeApprovalInput {
  input: DocumentSelectionRequest;
  review_fingerprint: string;
  document_version_id: string;
}
export interface ReadinessResumeApproval extends DocumentSelectionRequest {
  review_fingerprint: string;
  document_version_id: string;
  confirmation_phrase: string;
}

export interface Application {
  id: string;
  workflow_id: string;
  profile_id: string;
  job_id: string;
  state: WorkflowState;
  selected_document_version_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface WorkflowCheckpoint {
  id: string;
  workflow_id: string;
  sequence: number;
  state: WorkflowState;
  page_fingerprint: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface WorkflowEvent {
  id: string;
  workflow_id: string;
  sequence: number;
  prior_state: WorkflowState;
  next_state: WorkflowState;
  actor: string;
  cause: string;
  verification: VerificationResult;
  retry_count: number;
  occurred_at: string;
}

export type BrowserEngine = "chromium" | "chrome" | "msedge";
export type BrowserSessionState =
  "STARTING" | "ACTIVE" | "USER_TAKEOVER" | "STOPPED" | "FAILED";
export type BrowserProfileState =
  "AVAILABLE" | "ACTIVE" | "CLEANUP_PENDING" | "RETIRED" | "INCONSISTENT";
export type BrowserActionKind =
  | "NAVIGATE"
  | "CLICK"
  | "FILL"
  | "SELECT"
  | "SELECT_LABEL"
  | "CHOOSE_CONTROLLED_OPTION"
  | "CHECK"
  | "UNCHECK"
  | "UPLOAD"
  | "WAIT_FOR"
  | "SCREENSHOT";

export type BrowserControlKind =
  | "TEXT"
  | "TEXT_AREA"
  | "EMAIL"
  | "TELEPHONE"
  | "NUMBER"
  | "DATE"
  | "SELECT"
  | "RADIO_GROUP"
  | "CHECKBOX"
  | "FILE_UPLOAD"
  | "SIGNATURE"
  | "DISCLOSURE"
  | "BUTTON"
  | "LINK"
  | "CUSTOM";

export interface BrowserControlOption {
  value: string;
  label: string;
  locator?: Record<string, unknown> | null;
}

export interface BrowserObservedControl {
  index: number;
  control_key: string;
  kind: BrowserControlKind;
  tag: string;
  input_type: string;
  role: string;
  element_id: string;
  field_name: string;
  group_label: string;
  label: string;
  label_source: string;
  text: string;
  href: string;
  resolved_href?: string;
  href_has_query?: boolean;
  href_has_fragment?: boolean;
  href_has_credentials?: boolean;
  href_download?: boolean;
  observed_target?:
    import("./employer-handoff.js").BrowserObservedTarget | null;
  canonical_field: string;
  section_path: string[];
  repeat_group: string;
  repeat_index?: number | null;
  repeat_count: number;
  conditional_region: string;
  conditional_trigger: string;
  widget_popup: string;
  widget_expanded?: boolean | null;
  widget_multiselectable: boolean;
  widget_searchable: boolean;
  widget_contenteditable?: boolean;
  widget_controls_one_visible_listbox: boolean;
  accept: string;
  checked: boolean;
  required: boolean;
  native_required: boolean;
  accessible_required: boolean;
  disabled: boolean;
  native_disabled: boolean;
  inherited_disabled: boolean;
  accessible_disabled: boolean;
  read_only: boolean;
  native_read_only: boolean;
  accessible_read_only: boolean;
  busy: boolean;
  control_busy: boolean;
  form_busy: boolean;
  inert: boolean;
  direct_inert: boolean;
  inherited_inert: boolean;
  accessibility_hidden: boolean;
  direct_accessibility_hidden: boolean;
  inherited_accessibility_hidden: boolean;
  visible: boolean;
  will_validate: boolean;
  constraint_satisfied: boolean;
  accessible_invalid: boolean;
  legal_attestation: boolean;
  character_limit?: number | null;
  minimum_number?: number | null;
  maximum_number?: number | null;
  earliest_date?: string | null;
  latest_date?: string | null;
  options: BrowserControlOption[];
  locator?: Record<string, unknown> | null;
}

export interface BrowserTab {
  index: number;
  url: string;
  title: string;
  active: boolean;
}

export interface BrowserHeading {
  level: 1 | 2 | 3;
  text: string;
}

export interface BrowserStructuredJobPosting {
  title: string;
  employer: string;
  location: string | null;
  description: string;
  source_url: string | null;
  identifier: string | null;
}

export interface BrowserObservation {
  authority_context?:
    import("./employer-handoff.js").BrowserAuthorityContext | null;
  private_context?:
    import("./employer-handoff.js").BrowserPrivateContext | null;
  sequence: number;
  url: string;
  title: string;
  origin: string;
  page_type: string;
  page_fingerprint: string;
  headings: BrowserHeading[];
  structured_job_postings?: BrowserStructuredJobPosting[];
  structured_job_postings_complete?: boolean;
  tabs: BrowserTab[];
  accessibility_snapshot: string;
  visible_text: string;
  controls: BrowserObservedControl[];
  validation_errors: string[];
  modals: string[];
  console_errors: string[];
  network_failures: string[];
  upload_status: string[];
  download_status: string[];
  screenshot_path: string;
  trace_path?: string | null;
  previous_action?: string | null;
  observed_at: string;
}

export interface BrowserSessionSnapshot {
  id: string;
  workflow_id: string;
  engine: BrowserEngine;
  profile_name: string;
  state: BrowserSessionState;
  current_url: string;
  allowed_origins: string[];
  observation?: BrowserObservation | null;
  action_count: number;
  trace_path?: string | null;
  created_at: string;
  updated_at: string;
}

export interface BrowserProfileSnapshot {
  engine: BrowserEngine;
  profile_name: string;
  state: BrowserProfileState;
  allowed_origins: string[];
  session_count: number;
  last_used_at: string;
  pending_cleanup_id: string | null;
}

export interface BrowserProfileRetirementPreview extends BrowserProfileSnapshot {
  file_count: number;
  directory_count: number;
  total_bytes: number;
  review_fingerprint: string;
  notice: string;
}

export interface BrowserProfileRetirementResult {
  engine: BrowserEngine;
  profile_name: string;
  removed: true;
  retired_at: string;
  notice: string;
}

export interface BrowserProfileCleanupPreview extends BrowserProfileSnapshot {
  cleanup_id: string;
  file_count: number;
  directory_count: number;
  total_bytes: number;
  review_fingerprint: string;
  notice: string;
}

export interface BrowserProfileCleanupResult {
  engine: BrowserEngine;
  profile_name: string;
  cleanup_id: string;
  removed: true;
  cleaned_at: string;
  notice: string;
}

export interface BrowserFieldReconciliationPreview {
  operation_id: string;
  attempt_id: string;
  session_id: string;
  action_kind: BrowserActionKind;
  verification_kind:
    "VALUE_EQUALS" | "SELECTED_LABEL_EQUALS" | "CHECKED_EQUALS";
  page_fingerprint: string;
  review_fingerprint: string;
  notice: string;
}

export interface BrowserFieldReconciliationResult {
  operation_id: string;
  attempt_id: string;
  session_id: string;
  action_kind: BrowserActionKind;
  page_fingerprint: string;
  reconciliation_kind: "BROWSER_FIELD_VALUE_CONFIRMED";
  reconciled_at: string;
  notice: string;
}

export interface BrowserNavigationReconciliationPreview {
  operation_id: string;
  attempt_id: string;
  session_id: string;
  navigation_scope: "GREENHOUSE_STAGE" | "EXACT_URL";
  source_page_type: string;
  result_page_type: string;
  result_page_fingerprint: string;
  review_fingerprint: string;
  notice: string;
}

export interface BrowserNavigationReconciliationResult {
  operation_id: string;
  attempt_id: string;
  session_id: string;
  navigation_scope: "GREENHOUSE_STAGE" | "EXACT_URL";
  source_page_type: string;
  result_page_type: string;
  result_page_fingerprint: string;
  reconciliation_kind: "BROWSER_NAVIGATION_CONFIRMED";
  reconciled_at: string;
  notice: string;
}

export interface BrowserUploadReconciliationPreview {
  operation_id: string;
  attempt_id: string;
  session_id: string;
  file_name: string;
  page_type: string;
  result_page_fingerprint: string;
  review_fingerprint: string;
  notice: string;
}

export interface BrowserUploadReconciliationResult {
  operation_id: string;
  attempt_id: string;
  session_id: string;
  file_name: string;
  page_type: string;
  result_page_fingerprint: string;
  reconciliation_kind: "BROWSER_UPLOAD_CONFIRMED";
  reconciled_at: string;
  notice: string;
}

export interface BrowserSubmissionReconciliationPreview {
  operation_id: string;
  attempt_id: string;
  session_id: string;
  source_page_type: string;
  result_page_type: string;
  result_page_fingerprint: string;
  review_fingerprint: string;
  notice: string;
}

export interface BrowserSubmissionReconciliationResult {
  operation_id: string;
  attempt_id: string;
  session_id: string;
  source_page_type: string;
  result_page_type: string;
  result_page_fingerprint: string;
  reconciliation_kind: "BROWSER_SUBMISSION_CONFIRMED";
  reconciled_at: string;
  notice: string;
}

export type PortalCapability =
  | "SEARCH"
  | "JOB_EXTRACTION"
  | "APPLICATION_LAUNCH"
  | "MULTI_PAGE_FORM"
  | "DOCUMENT_UPLOAD"
  | "SUBMISSION"
  | "CONFIRMATION"
  | "LOGIN"
  | "MFA"
  | "CAPTCHA"
  | "QUESTIONNAIRE"
  | "ASSESSMENT"
  | "SAVED_JOBS";

export type PortalKind =
  | "REFERENCE_ATS"
  | "LINKEDIN"
  | "INDEED"
  | "MONSTER"
  | "CAREERBUILDER"
  | "DICE"
  | "ZIPRECRUITER"
  | "GLASSDOOR"
  | "COMPANY_CAREERS"
  | "WORKDAY"
  | "TALEO"
  | "GREENHOUSE";

export interface PortalFingerprintRule {
  page_type: string;
  required_signals: string[];
  capability: PortalCapability;
  minimum_confidence: number;
}

export interface PortalAdapterDefinition {
  kind: PortalKind;
  display_name: string;
  domains: string[];
  strategy: "NATIVE_ADAPTER" | "GENERIC_AGENT";
  capabilities: PortalCapability[];
  fingerprints: PortalFingerprintRule[];
  confirmation: {
    page_types: string[];
    required_text_patterns: string[];
    require_identifier: boolean;
  };
  support_status: "REPLAY_VALIDATED" | "LIVE_VALIDATION_REQUIRED" | "DISABLED";
  production_enabled: boolean;
  replay_validated_page_types: string[];
  live_validated_page_types: string[];
  limitations: string[];
  adapter_version: string;
}

export interface PortalPageMatch {
  portal: PortalKind;
  capability: PortalCapability;
  page_type: string;
  confidence: number;
  matched_signals: string[];
  page_fingerprint: string;
  requires_user_intervention: boolean;
}

export interface PortalQualification {
  score: number;
  threshold: number;
  eligible: boolean;
  matched_terms: string[];
  missing_terms: string[];
  evidence_claim_ids: string[];
}

export interface PortalFieldMapping {
  page_type: string;
  canonical_field: string;
  label: string;
  required: boolean;
}

export interface SubmissionEvidence {
  confirmation_code: string;
  confirmation_url: string;
  page_fingerprint: string;
  visible_signal: string;
  verified_at: string;
}

export interface ReferencePortalRunCreate {
  profile_id: string;
  portal_origin: string;
  query: string;
  minimum_fit_score: number;
}

export interface PortalRunSnapshot {
  id: string;
  portal: "REFERENCE_ATS";
  capabilities: PortalCapability[];
  workflow_id: string;
  application_id: string;
  browser_session_id: string;
  profile_id: string;
  job_id: string;
  state: WorkflowState;
  portal_origin: string;
  query: string;
  deduplicated: boolean;
  qualification: PortalQualification;
  selected_document_version_id: string;
  field_mappings: PortalFieldMapping[];
  review_fingerprint: string;
  submission_evidence?: SubmissionEvidence | null;
  trace_path?: string | null;
  created_at: string;
  updated_at: string;
}

export type SupervisedPortalRunState =
  | "AWAITING_USER"
  | "INTERVENTION_REQUIRED"
  | "READY_TO_SUBMIT"
  | "SUBMISSION_UNCERTAIN"
  | "SUBMISSION_CONFIRMED"
  | "STOPPED";
export type SupervisedPortalDisposition =
  | "USER_ACTION_REQUIRED"
  | "MANUAL_INTERVENTION_REQUIRED"
  | "FINAL_CONFIRMATION_REQUIRED"
  | "CONFIRMATION_VERIFIED"
  | "CONFIRMATION_UNCERTAIN"
  | "STOPPED";
export type PortalInterventionReason =
  | "USER_TAKEOVER"
  | "LOGIN"
  | "MFA"
  | "CAPTCHA"
  | "ASSESSMENT"
  | "LEGAL_ATTESTATION"
  | "FINAL_SUBMISSION"
  | "SITE_CHANGED";

export interface SupervisedPortalRunCreate {
  workflow_id: string;
  portal: PortalKind;
  start_url: string;
  profile_name: string;
  engine: BrowserEngine;
  allowed_origins: string[];
}

export interface SupervisedPortalLinkCandidate {
  control_key: string;
  label: string;
  target_origin: string;
  target_path: string;
}

export interface SupervisedPortalLinkNavigationPreview extends SupervisedPortalLinkCandidate {
  run_id: string;
  browser_session_id: string;
  source_page_type: string;
  page_fingerprint: string;
  review_fingerprint: string;
  notice: string;
}

export interface LinkedInJobIdentityReview {
  policy_version: "linkedin-job-identity-v1";
  run_id: string;
  browser_session_id: string;
  source_url: string;
  external_id: string;
  title: string;
  page_fingerprint: string;
  review_fingerprint: string;
  captured_at: string;
  notice: "Read-only identity review. No job was imported and no LinkedIn action was performed.";
}

export interface LinkedInJobPostingReview {
  policy_version: "linkedin-job-posting-v1";
  run_id: string;
  browser_session_id: string;
  source_url: string;
  external_id: string;
  title: string;
  employer: string;
  location: string | null;
  description: string;
  description_hash: string;
  identity_review_fingerprint: string;
  page_fingerprint: string;
  review_fingerprint: string;
  captured_at: string;
  notice: "Read-only structured posting review. No job was imported and no LinkedIn action was performed.";
}

export interface SupervisedPortalStepEvidence {
  id: string;
  run_id: string;
  sequence: number;
  disposition: SupervisedPortalDisposition;
  capability?: PortalCapability | null;
  page_type: string;
  before_fingerprint: string;
  after_fingerprint: string;
  action_kind?: BrowserActionKind | null;
  action_fingerprint: string;
  verified: boolean;
  intervention_reasons: PortalInterventionReason[];
  created_at: string;
}

export type GreenhouseFormStage =
  "APPLICATION" | "DOCUMENTS" | "QUESTIONNAIRE" | "REVIEW" | "CONFIRMATION";

export type GreenhouseFormAction =
  | "OBSERVE_ONLY"
  | "REVIEW_FIELD"
  | "REVIEW_DOCUMENT_UPLOAD"
  | "USER_INTERVENTION"
  | "REVIEW_NAVIGATION"
  | "FINAL_SUBMISSION_GATE";

export type GreenhousePostconditionKind =
  | "VALUE_EQUALS"
  | "SELECTED_LABEL_EQUALS"
  | "CHECKED_EQUALS"
  | "REQUIRED_CONSTRAINT_VALID"
  | "UPLOAD_FILE_NAME_OBSERVED"
  | "NEXT_STAGE_OBSERVED"
  | "USER_VERIFIED"
  | "IDENTIFIER_BACKED_CONFIRMATION";

export interface GreenhouseControlContract {
  control_key: string;
  label: string;
  control_kind: BrowserControlKind;
  required: boolean;
  blocking: boolean;
  action: GreenhouseFormAction;
  postcondition: GreenhousePostconditionKind;
  reason: string;
}

export interface GreenhouseFormContractAssessment {
  policy_version: string;
  page_fingerprint: string;
  page_type: string;
  stage: GreenhouseFormStage;
  required_control_count: number;
  satisfied_required_count: number;
  review_field_count: number;
  upload_review_count: number;
  manual_intervention_count: number;
  navigation_control_key?: string | null;
  navigation_label?: string | null;
  ready_to_advance: boolean;
  controls: GreenhouseControlContract[];
  limitations: string[];
  review_fingerprint: string;
}

export type GreenhouseReviewedFormAction =
  "REVIEW_DOCUMENT_UPLOAD" | "REVIEW_NAVIGATION";

export interface GreenhouseFormActionInput {
  application_id: string;
  run_id: string;
  action: GreenhouseReviewedFormAction;
  control_key: string;
  form_review_fingerprint: string;
}

export type GreenhouseFormActionRequest = GreenhouseFormActionInput;

export interface GreenhouseFormActionPreview extends GreenhouseFormActionRequest {
  workflow_id: string;
  page_fingerprint: string;
  page_type: string;
  stage: GreenhouseFormStage;
  control_label: string;
  selected_document_version_id?: string | null;
  selected_document_file_name?: string | null;
  selected_document_sha256?: string | null;
  policy_version: string;
  preview_fingerprint: string;
  notice: string;
}

export interface GreenhouseFormActionApproval extends GreenhouseFormActionRequest {
  preview_fingerprint: string;
  confirmation_phrase: string;
}

export interface SupervisedPortalRunSnapshot {
  id: string;
  portal: PortalKind;
  workflow_id: string;
  browser_session_id: string;
  state: SupervisedPortalRunState;
  current_url: string;
  allowed_origins: string[];
  page_fingerprint: string;
  current_match?: PortalPageMatch | null;
  disposition: SupervisedPortalDisposition;
  intervention_reasons: PortalInterventionReason[];
  evidence: SupervisedPortalStepEvidence[];
  observed_controls: BrowserObservedControl[];
  reviewed_links?: SupervisedPortalLinkCandidate[];
  greenhouse_form?: GreenhouseFormContractAssessment | null;
  trace_path?: string | null;
  created_at: string;
  updated_at: string;
}

export type ChallengeKind = "CAPTCHA" | "QUESTIONNAIRE" | "ASSESSMENT" | "QUIZ";
export type ChallengeStatus =
  | "DETECTED"
  | "INTERVENTION_REQUIRED"
  | "IN_PROGRESS"
  | "REVIEW_REQUIRED"
  | "COMPLETED"
  | "FAILED"
  | "EXPIRED";
export type QuestionKind =
  | "TEXT"
  | "LONG_TEXT"
  | "SELECT"
  | "CHECKBOX"
  | "MULTIPLE_CHOICE"
  | "TRUE_FALSE"
  | "MATCHING"
  | "ORDERING"
  | "VISUAL";
export type AnswerSource =
  "CANDIDATE_PROFILE" | "ANSWER_LIBRARY" | "USER" | "AI_GATEWAY";

export interface ChallengeDetection {
  kind: ChallengeKind;
  page_type: string;
  provider?: string | null;
  captcha_type?: string | null;
  signatures: string[];
  page_fingerprint: string;
  detected_at: string;
}

export interface ChallengeQuestion {
  id: string;
  position: number;
  prompt: string;
  kind: QuestionKind;
  options: string[];
  required: boolean;
  character_limit?: number | null;
  canonical_field?: string | null;
  legal_attestation: boolean;
  signature_required: boolean;
}

export interface ChallengeAnswer {
  question_id: string;
  value: string;
  source: AnswerSource;
  provenance: Record<string, unknown>;
  confidence: number;
  verified: boolean;
  answered_at: string;
}

export interface ChallengeSessionSnapshot {
  id: string;
  workflow_id: string;
  browser_session_id: string;
  resume_state: WorkflowState;
  detection: ChallengeDetection;
  status: ChallengeStatus;
  instructions: string;
  questions: ChallengeQuestion[];
  answers: ChallengeAnswer[];
  current_position: number;
  flagged_question_ids: string[];
  time_limit_seconds?: number | null;
  elapsed_seconds: number;
  remaining_seconds?: number | null;
  review_fingerprint?: string | null;
  completion_signal?: string | null;
  retry_count: number;
  created_at: string;
  updated_at: string;
}

export interface ChallengeSessionCreate {
  workflow_id: string;
  browser_session_id: string;
  time_limit_seconds?: number | null;
}

export interface ChallengeAnswerCommand {
  question_id: string;
  value: string;
  source?: AnswerSource;
  confidence?: number;
}

export interface ChallengeAnswerSuggestion {
  question_id: string;
  value: string;
  source: AnswerSource;
  provenance: Record<string, unknown>;
  confidence: number;
}

export interface ChallengeModelRoute {
  question_id: string;
  tier: "FAST_TEXT" | "STRONG_REASONING" | "MULTIMODAL" | "LONG_CONTEXT";
  task_type: "ANSWER";
  required_capabilities: string[];
  cache_allowed: boolean;
  escalation_reason?: string | null;
}

export type IntegrationProvider =
  "GMAIL" | "OUTLOOK" | "GOOGLE_CALENDAR" | "OUTLOOK_CALENDAR";
export type IntegrationStatus =
  "NOT_CONFIGURED" | "AUTHORIZATION_REQUIRED" | "CONNECTED" | "ERROR";
export type MessageCategory =
  | "RECRUITER_INQUIRY"
  | "INTERVIEW_REQUEST"
  | "SCREENING_REQUEST"
  | "ASSESSMENT_INVITATION"
  | "APPLICATION_CONFIRMATION"
  | "STATUS_UPDATE"
  | "REJECTION"
  | "OFFER"
  | "JOB_ALERT"
  | "NEWSLETTER"
  | "SPAM_OR_UNRELATED";

export interface IntegrationHealth {
  provider: IntegrationProvider;
  status: IntegrationStatus;
  message: string;
  read_enabled: boolean;
  write_enabled: boolean;
  credential_reference?: string | null;
  granted_scopes: string[];
  account_hint?: string | null;
}

export type ProviderConfigurationSource =
  "NOT_CONFIGURED" | "IMPORT_PREVIEW" | "ENVIRONMENT" | "ENCRYPTED_DATABASE";

export interface ProviderConfigurationPreview {
  provider: IntegrationProvider;
  oauth_configured: boolean;
  requested_scopes: string[];
  read_enabled: boolean;
  write_enabled: boolean;
}

export interface ProviderConfigurationStatus {
  source: ProviderConfigurationSource;
  providers: ProviderConfigurationPreview[];
  automatic_categories: MessageCategory[];
  updated_at?: string | null;
}

export interface OAuthAuthorizationRequest {
  provider: IntegrationProvider;
  authorization_url: string;
  state: string;
  expires_at: string;
}

export interface OAuthAuthorizationState {
  provider: IntegrationProvider;
  status: IntegrationStatus;
  credential_reference?: string | null;
  granted_scopes: string[];
  expires_at?: string | null;
  account_hint?: string | null;
}

export interface NormalizedMessage {
  provider: IntegrationProvider;
  provider_message_id: string;
  provider_thread_id: string;
  sender: string;
  recipients: string[];
  subject: string;
  body_text: string;
  received_at: string;
  attachment_names: string[];
  referenced_identifiers: string[];
  referenced_urls: string[];
}

export interface CommunicationRecord {
  id: string;
  reply_context: MailReplyContext | null;
  reply_unavailable_reason: string | null;
  analysis: {
    message: NormalizedMessage;
    classification: {
      category: MessageCategory;
      confidence: number;
      matched_signals: string[];
      requires_review: boolean;
    };
    correlation: {
      workflow_id?: string | null;
      confidence: number;
      matched_signals: string[];
      requires_review: boolean;
    };
    reply_draft: {
      subject: string;
      body_text: string;
      category: MessageCategory;
      requires_review: boolean;
      auto_send_allowed: boolean;
      evidence: string[];
    };
    proposed_times: string[];
    time_proposal_requires_review: boolean;
  };
  received_at: string;
  created_at: string;
}

export interface ProviderMessageSyncResult {
  provider: IntegrationProvider;
  fetched_count: number;
  imported_count: number;
  duplicate_count: number;
  record_ids: string[];
  sync_mode: "INITIAL" | "INCREMENTAL" | "RECOVERY";
  cursor_updated_at: string;
}

export interface MailAttachmentManifest {
  profile_id: string;
  attachments: {
    document_version_id: string;
    document_id: string;
    file_name: string;
    media_type: string;
    sha256: string;
    size_bytes: number;
  }[];
  policy_version: "mail-attachments-v1";
}

export type CommunicationDraftMode = "REPLY" | "NEW_MESSAGE";

export interface MailReplyContext {
  policy_version: "mail-reply-v1";
  provider: "GMAIL" | "OUTLOOK";
  account_key: string;
  account_label: string;
  connection_fingerprint: string;
  source_record_id: string;
  source_message_id: string;
  source_thread_id: string;
  source_id_format: "GMAIL" | "GRAPH_IMMUTABLE";
  recipient: string;
  subject: string;
  rfc_message_id: string | null;
  references: string[];
  mime_reply_supported: boolean;
  fingerprint: string;
}

interface CommunicationDraftCreateCommon {
  analysis_id: string;
  workflow_id: string | null;
  body_text: string;
  category: MessageCategory;
  policy: "REVIEW_REQUIRED";
  document_version_ids: string[];
}

export type CommunicationDraftCreate = CommunicationDraftCreateCommon &
  (
    | { mode: "REPLY"; source_fingerprint: string }
    | {
        mode: "NEW_MESSAGE";
        provider: "GMAIL" | "OUTLOOK";
        recipient: string;
        subject: string;
      }
  );

export interface OutboundDraft {
  id: string;
  mode: CommunicationDraftMode | null;
  account_key: string | null;
  account_label: string | null;
  reply_context: MailReplyContext | null;
  analysis_id: string;
  workflow_id: string | null;
  provider: "GMAIL" | "OUTLOOK";
  provider_thread_id: string;
  recipient: string;
  subject: string;
  body_text: string;
  category: MessageCategory;
  policy: "REVIEW_REQUIRED" | "AUTOMATIC";
  document_version_ids: string[];
  attachment_manifest: MailAttachmentManifest | null;
  fingerprint: string;
  created_at: string;
  updated_at: string;
}

export interface CommunicationMutationAudit {
  id: string;
  kind: "SEND_MESSAGE" | "CREATE_CALENDAR_EVENT" | "UPDATE_CALENDAR_EVENT";
  provider: IntegrationProvider;
  resource_id: string;
  idempotency_key: string;
  fingerprint: string;
  status: "PLANNED" | "CONFIRMED" | "FAILED" | "ACCEPTED" | "UNCERTAIN";
  confirmed_by: string | null;
  provider_resource_id: string | null;
  error_code: string | null;
  occurred_at: string;
}

// Only the main process can establish that this review never dispatched a send.
// A rejected IPC response provides no such guarantee and must remain blocked.
export type CommunicationDraftSendResult =
  | CommunicationMutationAudit
  | null
  | { outcome: "NOT_DISPATCHED"; reason: "REVIEW_UNAVAILABLE" };

export interface CalendarEventSnapshot {
  provider_event_id: string;
  title: string;
  start_at: string;
  end_at: string;
  time_zone: string;
  attendees: string[];
  conferencing_url?: string | null;
  location?: string | null;
}

// Reviewed CREATE fields. V0.62 fails closed on invitations and conference creation.
export type CalendarCreateFields = Omit<
  CalendarEventSnapshot,
  "provider_event_id"
> & {
  attendee_notification_policy: "NONE";
  reminder_policy: "NONE";
  visibility_policy: "PRIVATE";
  availability_policy: "BUSY";
};

export interface CalendarMutationCreate {
  provider: "GOOGLE_CALENDAR" | "OUTLOOK_CALENDAR";
  workflow_id?: string | null;
  event: CalendarCreateFields;
}

export interface CalendarMutationPlan {
  id: string;
  provider: "GOOGLE_CALENDAR" | "OUTLOOK_CALENDAR";
  workflow_id: string | null;
  event: CalendarCreateFields | CalendarEventSnapshot;
  prior_event: CalendarEventSnapshot | null;
  kind: "CREATE_CALENDAR_EVENT" | "UPDATE_CALENDAR_EVENT";
  policy_version: "calendar-attempt-v1" | null;
  wire_contract_version: "calendar-create-wire-v1" | null;
  account_key: string | null;
  account_label: string | null;
  calendar_target: "PRIMARY" | null;
  id_assignment: "PROVIDER_NATIVE_DEDUPLICATED" | null;
  provider_dedupe_policy: "NATIVE_ATTEMPT_KEY_V1" | null;
  fingerprint: string;
  created_at: string;
}

export interface SyncedCalendarEvent {
  provider: IntegrationProvider;
  event: CalendarEventSnapshot;
  synced_at: string;
}

export interface ProviderCalendarSyncResult {
  provider: IntegrationProvider;
  fetched_count: number;
  stored_count: number;
  removed_count: number;
  window_start: string;
  window_end: string;
  synced_at: string;
}

export interface DailyCommunicationSummary {
  generated_at: string;
  analyzed_messages: number;
  review_required: number;
  scheduled_follow_ups: number;
  due_follow_ups: number;
  planned_mutations: number;
  confirmed_mutations: number;
}

export type FollowUpStatus = "SCHEDULED" | "DUE" | "COMPLETED" | "CANCELLED";

export interface FollowUp {
  id: string;
  workflow_id: string;
  reason: string;
  due_at: string;
  channel: IntegrationProvider;
  status: FollowUpStatus;
  dedupe_key: string;
  created_at: string;
  updated_at: string;
}

export type DesktopNotificationKind =
  | "MFA_REQUIRED"
  | "CAPTCHA_REQUIRED"
  | "USER_ACTION_REQUIRED"
  | "ASSESSMENT_REQUIRED"
  | "WORKFLOW_FAILED"
  | "SESSION_EXPIRING"
  | "SESSION_EXPIRED"
  | "RECRUITER_RESPONSE"
  | "INTERVIEW_REQUEST"
  | "INTERVIEW_REMINDER"
  | "OFFER_RECEIVED"
  | "FOLLOW_UP_DUE"
  | "BACKUP_FAILED"
  | "UPDATE_FAILED";

export type DesktopNotificationDestination =
  "WORKFLOWS" | "CHALLENGES" | "COMMUNICATIONS" | "OPERATIONS";

export interface DesktopNotificationItem {
  id: string;
  kind: DesktopNotificationKind;
  title: string;
  body: string;
  destination: DesktopNotificationDestination;
  severity: "info" | "warning" | "critical";
  occurred_at: string;
}

export interface DesktopNotificationStatus {
  native_enabled: boolean;
  native_supported: boolean;
  poll_interval_seconds: number;
  active_notifications: DesktopNotificationItem[];
  delivered_count: number;
  last_checked_at?: string | null;
  last_error?: string | null;
}

export type BackupCategory = "DATABASE" | "DOCUMENTS";
export type MediaCleanupState =
  "UPLOADING" | "IN_USE" | "DELETE_PENDING" | "MANUAL_REVIEW" | "DELETED";

/** Redacted recovery metadata; provider resource names and URIs are never public. */
export interface MediaCleanupPublicRecord {
  id: string;
  provider_id: string;
  state: MediaCleanupState;
  known_resource: boolean;
  attempts: number;
  reason: string | null;
  lease_until: string | null;
  next_attempt_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface MediaCleanupListResponse {
  items: MediaCleanupPublicRecord[];
}

export type BackupStatus = "CREATING" | "VERIFIED" | "FAILED";
export type RestoreStatus = "STAGED" | "APPLIED" | "FAILED";
export type LicenseStatus =
  | "DEVELOPMENT"
  | "ACTIVE"
  | "GRACE_PERIOD"
  | "EXPIRED"
  | "INVALID"
  | "NOT_CONFIGURED";

export interface BackupEntry {
  category: BackupCategory;
  relative_path: string;
  size_bytes: number;
  sha256: string;
}

export interface BackupManifest {
  id: string;
  format_version: number;
  application_version: string;
  schema_revision: string;
  label: string;
  categories: BackupCategory[];
  entries: BackupEntry[];
  encryption_key_id: string;
  archive_path: string;
  archive_sha256: string;
  archive_size_bytes: number;
  status: BackupStatus;
  created_at: string;
  verified_at?: string | null;
}

export interface BackupVerification {
  backup_id: string;
  valid: boolean;
  reasons: string[];
  verified_entries: number;
  verified_at: string;
}

export interface BackupSchedule {
  id: string;
  label: string;
  categories: BackupCategory[];
  interval_hours: number;
  enabled: boolean;
  next_run_at: string;
  last_run_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface RestorePlan {
  id: string;
  backup_id: string;
  categories: BackupCategory[];
  staged_path: string;
  file_count: number;
  fingerprint: string;
  status: RestoreStatus;
  created_at: string;
  applied_at?: string | null;
}

export interface LicenseState {
  status: LicenseStatus;
  message: string;
  entitlement?: {
    license_id: string;
    subject: string;
    device_public_key: string;
    features: string[];
    issued_at: string;
    expires_at: string;
    offline_grace_days: number;
  } | null;
  recovery_allowed: boolean;
  payment_enabled: boolean;
}

export interface HelpTopic {
  id: string;
  title: string;
  summary: string;
  steps: string[];
  context: string;
}

export type UpdateState =
  | "DISABLED"
  | "IDLE"
  | "CHECKING"
  | "AVAILABLE"
  | "DOWNLOADING"
  | "DOWNLOADED"
  | "UP_TO_DATE"
  | "ERROR";

export interface DesktopUpdateStatus {
  state: UpdateState;
  current_version: string;
  available_version?: string | null;
  progress_percent?: number | null;
  message: string;
  checked_at: string;
}

export interface SupportDiagnostics {
  generated_at: string;
  application_version: string;
  build_name: string;
  schema_revision: string;
  environment: string;
  process_status: string;
  queue: { total: number; active: number; retryable: number; terminal: number };
  recovery: {
    retried_actions: number;
    recovered_actions: number;
    recovery_rate: number;
    checkpoint_count: number;
  };
  sessions: {
    active: number;
    takeover: number;
    stopped: number;
    failed: number;
  };
  storage: {
    database_bytes: number;
    documents_bytes: number;
    browser_artifacts_bytes: number;
    backups_bytes: number;
    restore_staging_bytes: number;
  };
  backups_total: number;
  latest_backup_status?: string | null;
  models: OperationsDashboard["models"];
  portals: OperationsDashboard["portals"];
  workflows: {
    workflow_id: string;
    state: string;
    event_count: number;
    updated_at: string;
  }[];
  errors: {
    classification: string;
    component: string;
    action: string;
    retry_count: number;
    context_keys: string[];
    created_at: string;
  }[];
  traces: {
    workflow_id: string;
    file_name: string;
    size_bytes: number;
    available: boolean;
  }[];
  update_status: "MANAGED_BY_DESKTOP";
  redaction_policy_version: string;
}

export type ExternalEffectKind =
  "BROWSER_ACTION" | "AI_COMPLETION" | "AI_EMBEDDING" | "CALENDAR_UPDATE";

export type ExternalEffectStatus =
  "PREPARED" | "DISPATCHING" | "CONFIRMED" | "FAILED" | "UNCERTAIN";

export type ExternalEffectReconciliationKind =
  | "BROWSER_FIELD_VALUE_CONFIRMED"
  | "BROWSER_NAVIGATION_CONFIRMED"
  | "BROWSER_UPLOAD_CONFIRMED"
  | "BROWSER_SUBMISSION_CONFIRMED";

export interface ExternalEffectMetrics {
  total: number;
  unresolved: number;
  by_status: Partial<Record<ExternalEffectStatus, number>>;
  by_kind: Partial<Record<ExternalEffectKind, number>>;
}

export interface ExternalEffectPublicRecord {
  id: string;
  kind: ExternalEffectKind;
  subject_type: string;
  subject_id: string;
  status: ExternalEffectStatus;
  result_reference?: string | null;
  error_code?: string | null;
  attempt_count: number;
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
  reconciliation_available: boolean;
  reconciliation_kind?: ExternalEffectReconciliationKind | null;
  reconciled_at?: string | null;
}

export interface OperationsDashboard {
  generated_at: string;
  applications: {
    jobs_discovered: number;
    applications_total: number;
    submission_attempted: number;
    submission_confirmed: number;
    tracking_active: number;
    failed: number;
    duplicated: number;
    interviews_received: number;
    offers_received: number;
    recruiter_messages: number;
  };
  models: {
    invocations: number;
    successful: number;
    failed: number;
    input_tokens: number;
    output_tokens: number;
    cost_micros: number;
    average_latency_ms: number;
    by_provider: Record<string, number>;
  };
  portals: {
    portal: string;
    support_status: string;
    production_enabled: boolean;
    run_count: number;
    replay_validated_page_types: string[];
    live_validated_page_types: string[];
    limitations: string[];
  }[];
  application_report: {
    workflow_id: string;
    employer: string;
    title: string;
    state: string;
    submission_attempted: boolean;
    submission_confirmed: boolean;
    updated_at: string;
  }[];
  interview_report: {
    communication_id: string;
    workflow_id?: string | null;
    category: string;
    sender: string;
    subject: string;
    received_at: string;
  }[];
  external_effects: ExternalEffectMetrics;
  unresolved_external_effects: ExternalEffectPublicRecord[];
  backup_count: number;
  latest_backup?: BackupManifest | null;
  license: LicenseState;
}

export type DocumentKind =
  | "RESUME"
  | "COVER_LETTER"
  | "CERTIFICATION"
  | "EDUCATION"
  | "PORTFOLIO"
  | "OTHER";
export type DocumentOutputFormat = "DOCX" | "PDF";
export type ClaimVerificationStatus = "PROPOSED" | "VERIFIED" | "REJECTED";
export type ClaimPermittedUse = "PROFILE_ONLY" | "APPLICATIONS" | "ANY";
export type SensitivityLevel = "PUBLIC" | "PERSONAL" | "SENSITIVE";

export interface CandidateDocument {
  id: string;
  profile_id: string;
  kind: DocumentKind;
  display_name: string;
  variant_label: string;
  job_family_tags: string[];
  is_primary: boolean;
  archived: boolean;
  created_at: string;
}

export interface CandidateClaim {
  id: string;
  profile_id: string;
  evidence_source_id?: string | null;
  canonical_key: string;
  statement: string;
  claim_type: string;
  value: Record<string, unknown>;
  source_location?: string | null;
  context: Record<string, unknown>;
  start_date?: string | null;
  end_date?: string | null;
  confidence: number;
  verification_status: ClaimVerificationStatus;
  permitted_use: ClaimPermittedUse;
  sensitivity: SensitivityLevel;
  locked: boolean;
  superseded_by_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AnswerLibraryEntry {
  id: string;
  revision: number;
  profile_id: string;
  question: string;
  canonical_field: string;
  answer: string;
  evidence_claim_ids: string[];
  confidence: number;
  approved: boolean;
  locked: boolean;
  reuse_permission: ClaimPermittedUse;
  provenance: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AnswerLibraryInput {
  question: string;
  canonical_field: string;
  answer: string;
  evidence_claim_ids: string[];
  confidence: number;
  approved: boolean;
  locked: boolean;
  reuse_permission: ClaimPermittedUse;
  provenance: Record<string, unknown>;
}

export interface AnswerLibraryRevision {
  id: string;
  answer_id: string;
  profile_id: string;
  revision: number;
  question: string;
  canonical_field: string;
  answer: string;
  evidence_claim_ids: string[];
  confidence: number;
  approved: boolean;
  locked: boolean;
  reuse_permission: ClaimPermittedUse;
  provenance: Record<string, unknown>;
  created_at: string;
}

export type ApplicationAnswerStatus =
  | "NEEDS_REVIEW"
  | "DRAFTED"
  | "REVIEWED"
  | "PROMOTED"
  | "LEGACY_REVIEW_REQUIRED";

export type ApplicationAnswerSource =
  "UNANSWERED" | "LIBRARY_REUSE" | "GOVERNED_AI" | "USER_REVIEWED" | "LEGACY";

export type ApplicationAnswerKind =
  | "EXACT"
  | "SHORT_TEXT"
  | "LONG_TEXT"
  | "NUMBER"
  | "DATE"
  | "YES_NO"
  | "MULTIPLE_CHOICE"
  | "SALARY"
  | "AVAILABILITY"
  | "TECHNOLOGY_EXPERIENCE"
  | "BEHAVIORAL"
  | "EMPLOYER_SPECIFIC";

export interface ApplicationAnswerDraftInput {
  application_id: string;
  question: string;
  canonical_field: string;
  answer_kind: ApplicationAnswerKind;
  choices: string[];
  minimum_number?: number | null;
  maximum_number?: number | null;
  earliest_date?: string | null;
  latest_date?: string | null;
  character_limit: number;
  allow_ai: boolean;
  external_ai_consent: boolean;
  reuse_permission: ClaimPermittedUse;
}

export interface ApplicationAnswer {
  id: string;
  application_id: string;
  profile_id: string;
  job_id: string;
  revision: number;
  question: string;
  normalized_question: string;
  canonical_field: string;
  answer_kind: ApplicationAnswerKind;
  validation_rules: Record<string, unknown>;
  answer?: string | null;
  status: ApplicationAnswerStatus;
  source_type: ApplicationAnswerSource;
  source_answer_id?: string | null;
  library_answer_id?: string | null;
  evidence_claim_ids: string[];
  retrieval_results: Record<string, unknown>[];
  provider_id?: string | null;
  model_id?: string | null;
  prompt_version?: string | null;
  policy_version: string;
  confidence: number;
  character_limit: number;
  character_limit_applied: boolean;
  limitations: string[];
  user_edited: boolean;
  reuse_permission: ClaimPermittedUse;
  created_at: string;
  updated_at: string;
}

export interface ApplicationAnswerReviewInput {
  answer: string;
  evidence_claim_ids: string[];
  confidence: number;
  reuse_permission: ClaimPermittedUse;
}

export type PortalFieldControlKind =
  | "TEXT"
  | "TEXT_AREA"
  | "EMAIL"
  | "TELEPHONE"
  | "NUMBER"
  | "DATE"
  | "SELECT"
  | "SINGLE_SELECT_WIDGET"
  | "RADIO_GROUP"
  | "CHECKBOX"
  | "FILE_UPLOAD"
  | "SIGNATURE"
  | "DISCLOSURE"
  | "CUSTOM";

export type FieldAutomationPermission =
  "PROHIBITED" | "REVIEW_REQUIRED" | "AUTOFILL_ALLOWED";

export interface ObservedPortalField {
  portal: string;
  page_fingerprint: string;
  control_key: string;
  control_kind: PortalFieldControlKind;
  label: string;
  required: boolean;
  options: string[];
  character_limit?: number | null;
  minimum_number?: number | null;
  maximum_number?: number | null;
  earliest_date?: string | null;
  latest_date?: string | null;
  legal_attestation: boolean;
}

export interface ApplicationFieldBindingPreviewInput {
  application_answer_id: string;
  observed_field: ObservedPortalField;
}

export interface ApplicationFieldBindingPreview {
  application_id: string;
  application_answer_id: string;
  answer_revision: number;
  portal: string;
  page_fingerprint: string;
  control_key: string;
  control_kind: PortalFieldControlKind;
  label: string;
  required: boolean;
  options: string[];
  canonical_field: string;
  confidence: number;
  binding_source:
    "EXACT_CANONICAL_MATCH" | "ANSWER_QUESTION_MATCH" | "USER_CONFIRMED";
  answer_source: ApplicationAnswerSource;
  answer_status: ApplicationAnswerStatus;
  answer_kind: ApplicationAnswerKind;
  validation_rules: Record<string, unknown>;
  compatible: boolean;
  validation_errors: string[];
  proposed_permission: FieldAutomationPermission;
  review_fingerprint: string;
}

export interface ApplicationFieldBinding extends Omit<
  ApplicationFieldBindingPreview,
  "answer_status" | "compatible" | "validation_errors" | "proposed_permission"
> {
  id: string;
  binding_source: "USER_CONFIRMED";
  automation_permission: Exclude<FieldAutomationPermission, "PROHIBITED">;
  created_at: string;
  updated_at: string;
}

export interface ApplicationFieldExecution {
  id: string;
  binding_id: string;
  application_id: string;
  application_answer_id: string;
  answer_revision: number;
  supervised_run_id: string;
  browser_session_id: string;
  portal: string;
  page_fingerprint_before: string;
  page_fingerprint_after: string;
  control_key: string;
  action_kind:
    | "FILL"
    | "SELECT"
    | "SELECT_LABEL"
    | "CHOOSE_CONTROLLED_OPTION"
    | "CHECK"
    | "UNCHECK";
  verified: boolean;
  action_fingerprint: string;
  error?: string | null;
  created_at: string;
}

export type ApplicationFieldCoverageStatus =
  | "SATISFIED_ON_PAGE"
  | "READY_TO_EXECUTE"
  | "ALREADY_VERIFIED"
  | "MANUAL_REQUIRED"
  | "UNBOUND"
  | "STALE_BINDING"
  | "AMBIGUOUS_BINDING";

export interface ApplicationFieldCoverageItem {
  control_key: string;
  label: string;
  control_kind: PortalFieldControlKind;
  required: true;
  status: ApplicationFieldCoverageStatus;
  binding_id?: string | null;
  reason: string;
}

export interface ApplicationFieldCoverageReview {
  application_id: string;
  supervised_run_id: string;
  portal: string;
  page_fingerprint: string;
  required_control_count: number;
  satisfied_on_page_count: number;
  ready_to_execute_count: number;
  already_verified_count: number;
  manual_required_count: number;
  unbound_count: number;
  stale_binding_count: number;
  ambiguous_binding_count: number;
  items: ApplicationFieldCoverageItem[];
  review_fingerprint: string;
}

export interface CandidateKnowledgeSnapshot {
  profile_id: string;
  documents: CandidateDocument[];
  claims: CandidateClaim[];
  answers: AnswerLibraryEntry[];
}

export interface DocumentLayoutBlock {
  index: number;
  page?: number | null;
  row?: number | null;
  column?: number | null;
  table?: number | null;
  kind: string;
  style?: string | null;
  text: string;
}

export interface DocumentExtraction {
  parser: string;
  plain_text: string;
  blocks: DocumentLayoutBlock[];
  page_count: number;
  character_count: number;
  warnings: string[];
}

export interface CandidateDocumentImportResult {
  snapshot: CandidateKnowledgeSnapshot;
  extraction: DocumentExtraction;
}

export interface CandidateDocumentImportInput {
  variant_label: string;
  job_family_tags: string[];
  is_primary: boolean;
}

export interface DocumentSelectionRequest {
  application_id: string;
  kind: "RESUME";
  preferred_tags: string[];
  excluded_document_ids: string[];
  prefer_primary: boolean;
}

export interface DocumentRecommendation {
  document_id: string;
  document_version_id: string;
  display_name: string;
  variant_label: string;
  score: number;
  matched_job_family_tags: string[];
  matched_requirement_ids: string[];
  reasons: string[];
  is_primary: boolean;
}

export interface DocumentSelectionPreview {
  application_id: string;
  profile_id: string;
  job_id: string;
  employer: string;
  title: string;
  current_document_version_id?: string | null;
  recommended_document_version_id: string;
  recommendations: DocumentRecommendation[];
  review_fingerprint: string;
}

export interface DocumentSelectionAudit {
  id: string;
  application_id: string;
  profile_id: string;
  job_id: string;
  document_id: string;
  document_version_id: string;
  score: number;
  review_fingerprint: string;
  criteria: Record<string, unknown>;
  reasons: string[];
  created_at: string;
}

export interface TailoredDocumentRequest {
  application_id: string;
  kind: "RESUME" | "COVER_LETTER";
  output_format: DocumentOutputFormat;
  variant_label: string;
  max_claims: number;
  template: "PROFESSIONAL" | "COMPACT";
  ranking_mode: "DETERMINISTIC" | "GOVERNED_AI";
  external_ai_consent: boolean;
}

export interface TailoredDocumentSection {
  heading: string;
  paragraphs: string[];
  evidence_claim_ids: string[];
}

export interface TailoredDocumentPreview {
  application_id: string;
  profile_id: string;
  job_id: string;
  kind: "RESUME" | "COVER_LETTER";
  output_format: DocumentOutputFormat;
  employer: string;
  title: string;
  variant_label: string;
  template: "PROFESSIONAL" | "COMPACT";
  ranking_mode: "DETERMINISTIC" | "GOVERNED_AI";
  ranking_method: string;
  ranking_notice?: string | null;
  sections: TailoredDocumentSection[];
  selected_claim_ids: string[];
  matched_requirement_ids: string[];
  missing_required_requirements: string[];
  review_fingerprint: string;
}

export interface DocumentGenerationAudit {
  id: string;
  application_id: string;
  profile_id: string;
  job_id: string;
  document_version_id: string;
  kind: "RESUME" | "COVER_LETTER";
  output_format: DocumentOutputFormat;
  template: "PROFESSIONAL" | "COMPACT";
  ranking_mode: "DETERMINISTIC" | "GOVERNED_AI";
  ranking_method: string;
  review_fingerprint: string;
  evidence_claim_ids: string[];
  requirement_ids: string[];
  missing_required_requirements: string[];
  created_at: string;
}

export interface TailoredDocumentResult {
  preview: TailoredDocumentPreview;
  document: CandidateDocument;
  version: {
    id: string;
    document_id: string;
    version: number;
    file_name: string;
    media_type: string;
    sha256: string;
    parser_version: string;
    page_count: number;
    character_count: number;
    created_at: string;
  };
  audit: DocumentGenerationAudit;
}

export type WorkflowControlAction =
  "ADVANCE" | "PAUSE" | "RESUME" | "RETRY" | "TAKEOVER" | "STOP";

export interface WorkflowRunSnapshot {
  workflow_id: string;
  application_id: string;
  profile_id: string;
  candidate_display_name: string;
  employer: string;
  title: string;
  state: WorkflowState;
  progress: number;
  updated_at: string;
  events: WorkflowEvent[];
  allowed_controls?: WorkflowControlAction[];
}

export interface CandidateProfileCreate {
  display_name: string;
  contact: ContactDetails;
}

export interface MockWorkflowCreate {
  profile_id: string;
  employer: string;
  title: string;
}

export type BackendRuntimeState = "starting" | "ready" | "degraded" | "stopped";

export interface BackendRuntimeStatus {
  state: BackendRuntimeState;
  message: string;
  checked_at: string;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  service: "job-apply-pro-backend";
  version: string;
  build: string;
  environment: string;
}

export interface DashboardMetric {
  label: string;
  value: number;
  delta: string;
  tone: "indigo" | "emerald" | "amber" | "slate";
}

export interface QueueItem {
  id: string;
  employer: string;
  role: string;
  state: WorkflowState;
  progress: number;
  mode: "Supervised" | "Autonomous";
}

export interface ActivityItem {
  id: string;
  title: string;
  detail: string;
  occurred_at: string;
  severity: "info" | "success" | "warning";
}

export interface DashboardSummary {
  metrics: DashboardMetric[];
  queue: QueueItem[];
  activity: ActivityItem[];
  automation_enabled: boolean;
}

export interface DesktopBridge {
  platform:
    | "aix"
    | "android"
    | "darwin"
    | "freebsd"
    | "haiku"
    | "linux"
    | "openbsd"
    | "sunos"
    | "win32";
  versions: {
    electron: string;
    chrome: string;
    node: string;
  };
  workbench: ConfigurationDesktopApi &
    ScheduledApplicationsApi & {
      previewFinalSubmissionReviewed(
        input: FinalSubmissionReviewInput,
      ): Promise<FinalSubmissionPreview>;
      submitFinalApplicationReviewed(
        input: FinalSubmissionSubmitInput,
      ): Promise<FinalSubmissionResult | null>;
      listFinalSubmissions(
        input: ApplicationAuthorityScope,
      ): Promise<FinalSubmissionResult[]>;
      reconcileFinalSubmission(
        input: FinalSubmissionReceiptInput,
      ): Promise<FinalSubmissionResult>;
      cancelFinalSubmissionReview(
        input: FinalSubmissionReviewInput,
      ): Promise<null>;
      getStatus(): Promise<BackendRuntimeStatus>;
      listWorkflows(): Promise<WorkflowRunSnapshot[]>;
      getJobReadiness(applicationId: string): Promise<JobReadinessSnapshot>;
      previewJobRequirements(
        input: RequirementsRequest,
      ): Promise<RequirementsPreview>;
      approveJobRequirements(
        input: ReadinessRequirementsApprovalInput,
      ): Promise<JobReadinessSnapshot | null>;
      previewJobQualification(
        input: QualificationRequest,
      ): Promise<QualificationPreview>;
      approveJobQualification(
        input: ReadinessQualificationApprovalInput,
      ): Promise<JobReadinessSnapshot | null>;
      previewJobResume(
        input: DocumentSelectionRequest,
      ): Promise<ReadinessSelectionPreview>;
      approveJobResume(
        input: ReadinessResumeApprovalInput,
      ): Promise<JobReadinessSnapshot | null>;
      reviewSavedBoardLaunch(
        input: BoardApplicationReview,
      ): Promise<BoardApplicationResult | null>;
      cancelSavedBoardLaunchReview(
        input: BoardApplicationReview,
      ): Promise<void>;
      previewGreenhouseApplicationLaunch(
        applicationId: string,
      ): Promise<GreenhouseApplicationLaunchPreview>;
      startGreenhouseApplicationLaunch(
        input: GreenhouseApplicationLaunchInput,
      ): Promise<SupervisedPortalRunSnapshot | null>;
      executeGreenhouseFormAction(
        input: GreenhouseFormActionInput,
      ): Promise<SupervisedPortalRunSnapshot | null>;
      listGreenhouseJobs(
        input: GreenhouseJobListInput,
      ): Promise<GreenhouseJobList>;
      reviewGreenhouseJob(
        input: GreenhouseJobReviewInput,
      ): Promise<GreenhouseJobReview>;
      importGreenhouseJob(
        input: GreenhouseJobImportInput,
      ): Promise<GreenhouseImportResult>;
      listBrowserSessions(
        workflowId?: string,
      ): Promise<BrowserSessionSnapshot[]>;
      listBrowserProfiles(): Promise<BrowserProfileSnapshot[]>;
      retireBrowserProfile(
        engine: BrowserEngine,
        profileName: string,
      ): Promise<BrowserProfileRetirementResult | null>;
      cleanupBrowserProfile(
        engine: BrowserEngine,
        profileName: string,
        cleanupId: string,
      ): Promise<BrowserProfileCleanupResult | null>;
      reconcileBrowserField(
        operationId: string,
        sessionId: string,
      ): Promise<BrowserFieldReconciliationResult | null>;
      reconcileBrowserNavigation(
        operationId: string,
        sessionId: string,
      ): Promise<BrowserNavigationReconciliationResult | null>;
      reconcileBrowserUpload(
        operationId: string,
        sessionId: string,
      ): Promise<BrowserUploadReconciliationResult | null>;
      reconcileBrowserSubmission(
        operationId: string,
        sessionId: string,
      ): Promise<BrowserSubmissionReconciliationResult | null>;
      getCandidateKnowledge(
        profileId: string,
      ): Promise<CandidateKnowledgeSnapshot>;
      selectAndImportResume(
        profileId: string,
        input: CandidateDocumentImportInput,
      ): Promise<CandidateDocumentImportResult | null>;
      previewDocumentSelection(
        input: DocumentSelectionRequest,
      ): Promise<DocumentSelectionPreview>;
      approveDocumentSelection(
        input: DocumentSelectionRequest,
        documentVersionId: string,
        reviewFingerprint: string,
      ): Promise<DocumentSelectionAudit | null>;
      reviewCandidateClaim(
        claimId: string,
        approved: boolean,
      ): Promise<CandidateClaim>;
      createAnswer(
        profileId: string,
        input: AnswerLibraryInput,
      ): Promise<AnswerLibraryEntry | null>;
      updateAnswer(
        answerId: string,
        expectedRevision: number,
        input: AnswerLibraryInput,
      ): Promise<AnswerLibraryEntry | null>;
      listAnswerRevisions(answerId: string): Promise<AnswerLibraryRevision[]>;
      draftApplicationAnswer(
        input: ApplicationAnswerDraftInput,
      ): Promise<ApplicationAnswer>;
      listApplicationAnswers(
        applicationId: string,
      ): Promise<ApplicationAnswer[]>;
      reviewApplicationAnswer(
        answerId: string,
        expectedRevision: number,
        input: ApplicationAnswerReviewInput,
      ): Promise<ApplicationAnswer | null>;
      promoteApplicationAnswer(
        answerId: string,
        expectedRevision: number,
      ): Promise<ApplicationAnswer | null>;
      previewApplicationFieldBinding(
        input: ApplicationFieldBindingPreviewInput,
      ): Promise<ApplicationFieldBindingPreview>;
      approveApplicationFieldBinding(
        input: ApplicationFieldBindingPreviewInput,
        expectedAnswerRevision: number,
        reviewFingerprint: string,
        automationPermission: Exclude<FieldAutomationPermission, "PROHIBITED">,
      ): Promise<ApplicationFieldBinding | null>;
      listApplicationFieldBindings(
        applicationId: string,
      ): Promise<ApplicationFieldBinding[]>;
      executeApplicationField(
        runId: string,
        bindingId: string,
        reviewPageFingerprint: string,
        greenhouseFormReviewFingerprint: string | null,
        applicationId: string,
        controlKey: string,
      ): Promise<ApplicationFieldExecution | null>;
      listApplicationFieldExecutions(
        applicationId: string,
      ): Promise<ApplicationFieldExecution[]>;
      reviewApplicationFieldCoverage(
        runId: string,
        applicationId: string,
      ): Promise<ApplicationFieldCoverageReview>;
      previewTailoredDocument(
        input: TailoredDocumentRequest,
      ): Promise<TailoredDocumentPreview>;
      generateTailoredDocument(
        input: TailoredDocumentRequest,
        reviewFingerprint: string,
      ): Promise<TailoredDocumentResult | null>;
      listCandidates(): Promise<CandidateSummary[]>;
      createCandidate(input: CandidateProfileCreate): Promise<CandidateProfile>;
      startMockWorkflow(
        input: MockWorkflowCreate,
      ): Promise<WorkflowRunSnapshot>;
      controlWorkflow(
        workflowId: string,
        action: WorkflowControlAction,
      ): Promise<WorkflowRunSnapshot>;
      listPortalRuns(): Promise<PortalRunSnapshot[]>;
      listPortalCatalog(): Promise<PortalAdapterDefinition[]>;
      prepareReferencePortal(
        input: ReferencePortalRunCreate,
      ): Promise<PortalRunSnapshot>;
      confirmReferencePortal(
        runId: string,
        reviewFingerprint: string,
      ): Promise<PortalRunSnapshot>;
      previewApplicationRoute(
        runId: string,
        controlKey: string,
        expectedPageFingerprint: string,
      ): Promise<ApplicationRoute>;
      previewFullApplication(
        runId: string,
        expectedPageFingerprint: string,
      ): Promise<FullApplicationAssessment>;
      reviewBoardAssessment(runId: string): Promise<SupervisedBoardAssessment>;
      getScheduledStepPolling(): Promise<ScheduledStepPollingStatus>;
      setScheduledStepPolling(
        enabled: boolean,
        expectedRevision: number,
      ): Promise<ScheduledStepPollingStatus | null>;
      listScheduledStepGrants(profileId: string): Promise<ScheduledStepGrant[]>;
      listScheduledStepReports(
        profileId: string,
      ): Promise<ScheduledStepReport[]>;
      revokeScheduledStepGrant(
        profileId: string,
        grantId: string,
        expectedRevision: number,
      ): Promise<ScheduledStepGrant | null>;
      runScheduledStepDue(
        profileId: string,
        grantId: string,
        expectedRevision: number,
      ): Promise<ScheduledStepReport | null>;
      listSupervisedPortalRuns(): Promise<SupervisedPortalRunSnapshot[]>;
      startSupervisedPortal(
        input: SupervisedPortalRunCreate,
      ): Promise<SupervisedPortalRunSnapshot>;
      captureSupervisedPortal(
        runId: string,
        priorPageFingerprint: string,
      ): Promise<SupervisedPortalRunSnapshot>;
      reviewLinkedInJobIdentity(
        runId: string,
      ): Promise<LinkedInJobIdentityReview>;
      reviewLinkedInJobPosting(
        runId: string,
      ): Promise<LinkedInJobPostingReview>;
      listApplicationAuthorities(
        input: ApplicationAuthorityScope,
      ): Promise<ApplicationAuthorization[]>;
      listApplicationAuthoritySteps(
        input: ApplicationAuthorityStepsInput,
      ): Promise<ApplicationStepReceipt[]>;
      approveApplicationAuthorityReviewed(
        input: ApplicationAuthorityApproveInput,
      ): Promise<ApplicationAuthorization | null>;
      runApplicationAuthorityReviewed(
        input: ApplicationAuthorityCommandInput,
      ): Promise<ApplicationRunReport | null>;
      revokeApplicationAuthorityReviewed(
        input: ApplicationAuthorityCommandInput,
      ): Promise<ApplicationAuthorization | null>;
      cancelApplicationAuthorityReview(
        input: ApplicationAuthorityReview,
      ): Promise<void>;
      reviewAndExecuteEmployerStep(
        input: EmployerNativeStepInput,
      ): Promise<FullApplicationStepResult | null>;
      cancelEmployerStepReview(requestId: string): Promise<void>;
      getEmployerHandoffState(
        applicationId: string,
        profileId: string,
      ): Promise<EmployerHandoffState>;
      reviewAndOpenEmployer(
        input: EmployerOpenInput,
      ): Promise<EmployerLaunchResult | null>;
      reviewAndBindEmployer(
        input: EmployerBindInput,
      ): Promise<EmployerDestinationBinding | null>;
      reviewAndRevokeEmployer(
        input: EmployerRevokeInput,
      ): Promise<EmployerDestinationBinding | null>;
      reviewAndSaveBoardJob(
        input: BoardLocalSaveInput,
      ): Promise<BoardImportResult | null>;
      reviewAndSaveLinkedInJob(
        input: LinkedInLocalSaveInput,
      ): Promise<LinkedInImportResult | null>;
      navigateSupervisedPortalLink(
        runId: string,
        controlKey: string,
        expectedPageFingerprint: string,
      ): Promise<SupervisedPortalRunSnapshot | null>;
      submitSupervisedPortal(
        runId: string,
        reviewFingerprint: string,
        greenhouseFormReviewFingerprint?: string | null,
      ): Promise<SupervisedPortalRunSnapshot | null>;
      stopSupervisedPortal(runId: string): Promise<SupervisedPortalRunSnapshot>;
      listChallengeSessions(
        workflowId?: string,
      ): Promise<ChallengeSessionSnapshot[]>;
      detectChallenge(
        input: ChallengeSessionCreate,
      ): Promise<ChallengeSessionSnapshot>;
      getChallengeSuggestions(
        sessionId: string,
      ): Promise<ChallengeAnswerSuggestion[]>;
      getChallengeModelRoutes(
        sessionId: string,
      ): Promise<ChallengeModelRoute[]>;
      refreshChallenge(sessionId: string): Promise<ChallengeSessionSnapshot>;
      answerChallenge(
        sessionId: string,
        input: ChallengeAnswerCommand,
      ): Promise<ChallengeSessionSnapshot>;
      completeChallenge(
        sessionId: string,
        reviewFingerprint: string,
      ): Promise<ChallengeSessionSnapshot>;
      completeChallengeIntervention(
        sessionId: string,
        priorFingerprint: string,
      ): Promise<ChallengeSessionSnapshot>;
      listIntegrationHealth(): Promise<IntegrationHealth[]>;
      getProviderConfigurationStatus(): Promise<ProviderConfigurationStatus>;
      selectAndImportProviderConfiguration(): Promise<ProviderConfigurationStatus | null>;
      clearProviderConfiguration(): Promise<ProviderConfigurationStatus | null>;
      startProviderAuthorization(
        provider: IntegrationProvider,
      ): Promise<OAuthAuthorizationRequest>;
      revokeProviderAuthorization(
        provider: IntegrationProvider,
      ): Promise<OAuthAuthorizationState>;
      syncProviderMessages(
        provider: IntegrationProvider,
      ): Promise<ProviderMessageSyncResult>;
      syncProviderCalendar(
        provider: IntegrationProvider,
      ): Promise<ProviderCalendarSyncResult>;
      listSyncedCalendarEvents(): Promise<SyncedCalendarEvent[]>;
      createCalendarPlan(
        input: CalendarMutationCreate,
      ): Promise<CalendarMutationPlan>;
      reviewAndCreateCalendarEvent(
        id: string,
        fingerprint: string,
      ): Promise<
        | CommunicationMutationAudit
        | null
        | { outcome: "NOT_DISPATCHED"; reason: "REVIEW_UNAVAILABLE" }
      >;
      listCommunicationRecords(): Promise<CommunicationRecord[]>;
      listCommunicationDrafts(): Promise<OutboundDraft[]>;
      createCommunicationDraft(
        input: CommunicationDraftCreate,
      ): Promise<OutboundDraft>;
      sendCommunicationDraft(
        id: string,
        fingerprint: string,
      ): Promise<CommunicationDraftSendResult>;
      listCommunicationAudits(): Promise<CommunicationMutationAudit[]>;
      getDailyCommunicationSummary(): Promise<DailyCommunicationSummary>;
      getDesktopNotificationStatus(): Promise<DesktopNotificationStatus>;
      refreshDesktopNotifications(): Promise<DesktopNotificationStatus>;
      setNativeNotificationsEnabled(
        enabled: boolean,
      ): Promise<DesktopNotificationStatus>;
      getOperationsDashboard(): Promise<OperationsDashboard>;
      listMediaCleanup(): Promise<MediaCleanupListResponse>;
      retryMediaCleanup(): Promise<MediaCleanupListResponse>;
      resolveMediaCleanup(
        id: string,
        expectedUpdatedAt: string,
        confirmation: string,
      ): Promise<MediaCleanupListResponse>;
      listBackups(): Promise<BackupManifest[]>;
      listBackupSchedules(): Promise<BackupSchedule[]>;
      createBackup(label: string): Promise<BackupManifest>;
      createBackupSchedule(
        label: string,
        intervalHours: number,
      ): Promise<BackupSchedule>;
      verifyBackup(backupId: string): Promise<BackupVerification>;
      stageRestore(backupId: string): Promise<RestorePlan>;
      applyRestore(planId: string, fingerprint: string): Promise<boolean>;
      listHelpTopics(): Promise<HelpTopic[]>;
      exportSupportDiagnostics(): Promise<string | null>;
      getUpdateStatus(): Promise<DesktopUpdateStatus>;
      checkForUpdates(): Promise<DesktopUpdateStatus>;
      downloadUpdate(): Promise<DesktopUpdateStatus>;
      installUpdate(): Promise<void>;
      onUpdateStatus(
        listener: (status: DesktopUpdateStatus) => void,
      ): () => void;
      onDesktopNotificationStatus(
        listener: (status: DesktopNotificationStatus) => void,
      ): () => void;
      onDesktopNotificationActivated(
        listener: (destination: DesktopNotificationDestination) => void,
      ): () => void;
      onStatus(listener: (status: BackendRuntimeStatus) => void): () => void;
    };
}

export type {
  ApplicationRoute,
  FullApplicationAction,
  FullApplicationControl,
  FullApplicationAssessment,
} from "./application-routing.js";

export type {
  BoardStage,
  BoardDisposition,
  BoardApplicationMode,
  BoardJobIdentity,
  BoardLaunchRoute,
  BoardFormPlan,
  BoardJobPosting,
  BoardAdapterAssessment,
  SupervisedBoardAssessment,
} from "./board-adapters.js";

export type {
  ApplicationFieldExecutionApproval,
  FullApplicationStepApproval,
  FullApplicationStepResult,
} from "./full-application-execution.js";

export type {
  BoardSourceCapture,
  BoardSavedJobReview,
  BoardSourceReview,
  BoardJobImportInput,
  BoardLocalSaveInput,
  BoardImportResult,
} from "./board-discovery.js";

export type * from "./employer-handoff.js";

export type * from "./employer-desktop.js";

export type * from "./search-policy.js";

export type * from "./application-authority.js";

export type * from "./search-execution.js";

export type * from "./final-submission.js";
export type * from "./scheduled-applications.js";
