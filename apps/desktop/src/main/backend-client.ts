import type {
  RecurringPreparationCommand,
  RecurringPreparationView,
} from "@job-apply-pro/contracts";
import type {
  SetupProvider,
  ProviderSetupReview,
  ProviderSetupApproval,
} from "@job-apply-pro/contracts";
import type {
  RecurringSearchApproval,
  RecurringSearchCommand,
  RecurringSearchControl,
  RecurringSearchGrant,
  RecurringSearchOccurrence,
} from "@job-apply-pro/contracts";
import type {
  FinalSubmissionApproval,
  FinalSubmissionPreview,
  FinalSubmissionRequest,
  FinalSubmissionResult,
  ScheduledApplicationApproval,
  ScheduledApplicationGrant,
  ScheduledApplicationPreviewRequest,
  ScheduledApplicationReview,
} from "@job-apply-pro/contracts";
import type {
  BoardApplicationPreview,
  BoardApplicationApproval,
} from "@job-apply-pro/contracts";
import type {
  SearchExecutionView,
  SearchOpenApproval,
  SearchAccountApproval,
  SearchPolicyReference,
} from "@job-apply-pro/contracts";
import type {
  ApplicationAuthorityContext,
  ApplicationAuthorityPreviewRequest,
  ApplicationAuthorityApproval,
  ApplicationAuthorization,
  ApplicationStepReceipt,
  ApplicationRunReport,
} from "@job-apply-pro/contracts";
import type {
  EmployerHandoffState,
  EmployerHandoffAdmission,
  EmployerHandoffApproval,
  EmployerHandoffPreviewRequest,
  EmployerIdentityReviewRequest,
  EmployerDestinationBinding,
  EmployerBindingApproval,
  EmployerBindingRevocation,
} from "@job-apply-pro/contracts";
import type {
  ScheduledStepPollingStatus,
  ScheduledStepPollingUpdate,
  ScheduledStepContext,
  ScheduledStepGrant,
  ScheduledStepGrantRequest,
  ScheduledStepCommand,
  ScheduledStepReport,
} from "@job-apply-pro/contracts";
import type {
  FullApplicationStepApproval,
  FullApplicationStepResult,
} from "@job-apply-pro/contracts";
import {
  validateStepApproval,
  requireStepResult,
} from "./full-application-step.js";
import type { SupervisedBoardAssessment } from "@job-apply-pro/contracts";
import type {
  ApplicationRoute,
  FullApplicationAssessment,
} from "@job-apply-pro/contracts";
import type {
  RecurringConfiguration,
  ScheduleUpdate,
  ScheduleConfiguration,
  BudgetUpdate,
  ProfileDispatchBudget,
} from "@job-apply-pro/contracts";
import type {
  CapturedSearchReviewCommand,
  CapturedSearchReviewResult,
  SearchConfiguration,
  AccountBindingUpdate,
  SearchPolicyUpdate,
  StoredAccountBinding,
  StoredSearchPolicy,
} from "@job-apply-pro/contracts";
import { readFile } from "node:fs/promises";
import { basename } from "node:path";

import type {
  ApplicationAnswer,
  ApplicationAnswerDraftInput,
  ApplicationAnswerReviewInput,
  ApplicationFieldBinding,
  ApplicationFieldExecution,
  ApplicationFieldCoverageReview,
  ApplicationFieldBindingPreview,
  ApplicationFieldBindingPreviewInput,
  FieldAutomationPermission,
  BackupManifest,
  BackupSchedule,
  BackupVerification,
  AnswerLibraryEntry,
  AnswerLibraryInput,
  AnswerLibraryRevision,
  BrowserSessionSnapshot,
  BrowserEngine,
  BrowserFieldReconciliationPreview,
  BrowserFieldReconciliationResult,
  BrowserNavigationReconciliationPreview,
  BrowserNavigationReconciliationResult,
  BrowserSubmissionReconciliationPreview,
  BrowserSubmissionReconciliationResult,
  BrowserUploadReconciliationPreview,
  BrowserUploadReconciliationResult,
  BrowserProfileCleanupPreview,
  BrowserProfileCleanupResult,
  BrowserProfileRetirementPreview,
  BrowserProfileRetirementResult,
  BrowserProfileSnapshot,
  CandidateClaim,
  CandidateDocumentImportInput,
  CandidateDocumentImportResult,
  CandidateKnowledgeSnapshot,
  CandidateProfile,
  CandidateProfileCreate,
  CandidateSummary,
  ChallengeAnswerCommand,
  ChallengeAnswerSuggestion,
  ChallengeModelRoute,
  ChallengeSessionCreate,
  ChallengeSessionSnapshot,
  CalendarMutationCreate,
  CalendarMutationPlan,
  CommunicationRecord,
  CommunicationDraftCreate,
  CommunicationMutationAudit,
  OutboundDraft,
  DailyCommunicationSummary,
  DocumentSelectionAudit,
  DocumentSelectionPreview,
  DocumentSelectionRequest,
  FollowUp,
  GreenhouseImportResult,
  GreenhouseApplicationLaunchApproval,
  GreenhouseApplicationLaunchPreview,
  GreenhouseFormActionApproval,
  GreenhouseFormActionPreview,
  GreenhouseFormActionRequest,
  GreenhouseJobImportInput,
  GreenhouseJobList,
  GreenhouseJobListInput,
  GreenhouseJobReview,
  GreenhouseJobReviewInput,
  IntegrationHealth,
  IntegrationProvider,
  LinkedInJobIdentityReview,
  LinkedInJobPostingReview,
  LinkedInSavedJobReview,
  BoardSourceReview,
  BoardJobImportInput,
  BoardImportResult,
  LinkedInJobImportInput,
  LinkedInImportResult,
  HelpTopic,
  MockWorkflowCreate,
  MediaCleanupListResponse,
  OperationsDashboard,
  OAuthAuthorizationRequest,
  OAuthAuthorizationState,
  ProviderConfigurationStatus,
  ProviderCalendarSyncResult,
  ProviderMessageSyncResult,
  PortalRunSnapshot,
  PortalAdapterDefinition,
  ReferencePortalRunCreate,
  RestorePlan,
  SupervisedPortalLinkNavigationPreview,
  SupervisedPortalRunCreate,
  SupervisedPortalRunSnapshot,
  SupportDiagnostics,
  SyncedCalendarEvent,
  TailoredDocumentPreview,
  TailoredDocumentRequest,
  TailoredDocumentResult,
  WorkflowControlAction,
  WorkflowRunSnapshot,
  JobReadinessSnapshot,
  RequirementsRequest,
  RequirementsPreview,
  RequirementsApproval,
  QualificationRequest,
  QualificationPreview,
  QualificationApproval,
  ReadinessSelectionPreview,
  ReadinessResumeApproval,
} from "@job-apply-pro/contracts";

export class BackendApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "BackendApiError";
  }
}

export class BackendClient {
  constructor(
    private readonly baseUrl: string,
    private readonly token: string,
  ) {}

  async runtimeStatus(
    options: { signal?: AbortSignal; timeoutMs?: number } = {},
  ): Promise<void> {
    await this.request(
      "/runtime/status",
      options.signal ? { signal: options.signal } : {},
      options.timeoutMs,
    );
  }

  previewProviderSetup(
    profile: string,
    provider: SetupProvider,
  ): Promise<ProviderSetupReview> {
    return this.request(
      `/provider-setup/profiles/${encodeURIComponent(profile)}/preview`,
      { method: "POST", body: JSON.stringify({ provider }) },
    );
  }
  openProviderSetup(
    profile: string,
    review: string,
    approval: ProviderSetupApproval,
  ): Promise<BrowserSessionSnapshot> {
    return this.request(
      `/provider-setup/profiles/${encodeURIComponent(profile)}/reviews/${encodeURIComponent(review)}/open`,
      { method: "POST", body: JSON.stringify(approval) },
      120_000,
    );
  }
  listProviderSetupSessions(
    profile: string,
    provider: SetupProvider,
  ): Promise<BrowserSessionSnapshot[]> {
    return this.request(
      `/provider-setup/profiles/${encodeURIComponent(profile)}/sessions`,
      { method: "POST", body: JSON.stringify({ provider }) },
    );
  }
  closeProviderSetup(
    profile: string,
    session: string,
  ): Promise<BrowserSessionSnapshot> {
    return this.request(
      `/provider-setup/profiles/${encodeURIComponent(profile)}/sessions/${encodeURIComponent(session)}/close`,
      { method: "POST" },
    );
  }
  listRecurringPreparations(
    profileId: string,
  ): Promise<RecurringPreparationView[]> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/recurring-preparations`,
    );
  }
  prepareRecurringListing(
    profileId: string,
    command: RecurringPreparationCommand,
  ): Promise<RecurringPreparationView> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/recurring-preparations`,
      { method: "POST", body: JSON.stringify(command) },
    );
  }
  listRecurringSearches(profileId: string): Promise<RecurringSearchGrant[]> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/recurring`,
    );
  }
  previewRecurringSearch(
    profileId: string,
    command: RecurringSearchCommand,
  ): Promise<RecurringSearchGrant> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/recurring/preview`,
      { method: "POST", body: JSON.stringify(command) },
    );
  }
  approveRecurringSearch(
    profileId: string,
    grantId: string,
    approval: RecurringSearchApproval,
  ): Promise<RecurringSearchGrant> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/recurring/${encodeURIComponent(grantId)}/approve`,
      { method: "POST", body: JSON.stringify(approval) },
    );
  }
  controlRecurringSearch(
    profileId: string,
    grantId: string,
    command: RecurringSearchControl,
  ): Promise<RecurringSearchGrant> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/recurring/${encodeURIComponent(grantId)}/control`,
      { method: "POST", body: JSON.stringify(command) },
    );
  }
  listRecurringSearchOccurrences(
    profileId: string,
    grantId: string,
  ): Promise<RecurringSearchOccurrence[]> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/recurring/${encodeURIComponent(grantId)}/occurrences`,
    );
  }
  listSearchExecutions(profileId: string): Promise<SearchExecutionView[]> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/executions`,
    );
  }
  previewSearchOpen(
    profileId: string,
    reference: SearchPolicyReference,
  ): Promise<SearchExecutionView> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/executions/preview`,
      { method: "POST", body: JSON.stringify({ reference }) },
    );
  }
  openReviewedSearch(
    profileId: string,
    executionId: string,
    approval: SearchOpenApproval,
  ): Promise<SearchExecutionView> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/executions/${encodeURIComponent(executionId)}/open`,
      { method: "POST", body: JSON.stringify(approval) },
      120_000,
    );
  }
  previewSearchAccount(
    profileId: string,
    executionId: string,
  ): Promise<SearchExecutionView> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/executions/${encodeURIComponent(executionId)}/account-preview`,
      { method: "POST" },
      120_000,
    );
  }
  captureReviewedSearch(
    profileId: string,
    executionId: string,
    approval: SearchAccountApproval,
  ): Promise<SearchExecutionView> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/executions/${encodeURIComponent(executionId)}/capture`,
      { method: "POST", body: JSON.stringify(approval) },
      120_000,
    );
  }
  closeSearchExecution(
    profileId: string,
    executionId: string,
  ): Promise<SearchExecutionView> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/executions/${encodeURIComponent(executionId)}/close`,
      { method: "POST" },
      120_000,
    );
  }
  reviewCapturedSearch(
    profileId: string,
    command: CapturedSearchReviewCommand,
  ): Promise<CapturedSearchReviewResult> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/captured-results`,
      { method: "POST", body: JSON.stringify(command) },
    );
  }
  getSearchConfiguration(profileId: string): Promise<SearchConfiguration> {
    return this.request(`/search/profiles/${encodeURIComponent(profileId)}`);
  }
  saveAccountBinding(
    profileId: string,
    command: AccountBindingUpdate,
  ): Promise<StoredAccountBinding> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/binding`,
      { method: "POST", body: JSON.stringify(command) },
    );
  }
  saveSearchPolicy(
    profileId: string,
    command: SearchPolicyUpdate,
  ): Promise<StoredSearchPolicy> {
    return this.request(
      `/search/profiles/${encodeURIComponent(profileId)}/policy`,
      { method: "POST", body: JSON.stringify(command) },
    );
  }
  getRecurringConfiguration(
    profileId: string,
  ): Promise<RecurringConfiguration> {
    return this.request(`/recurring/profiles/${encodeURIComponent(profileId)}`);
  }
  saveRecurringSchedule(
    profileId: string,
    command: ScheduleUpdate,
  ): Promise<ScheduleConfiguration> {
    return this.request(
      `/recurring/profiles/${encodeURIComponent(profileId)}/schedule`,
      { method: "POST", body: JSON.stringify(command) },
    );
  }
  saveRecurringBudget(
    profileId: string,
    command: BudgetUpdate,
  ): Promise<ProfileDispatchBudget> {
    return this.request(
      `/recurring/profiles/${encodeURIComponent(profileId)}/budget`,
      { method: "POST", body: JSON.stringify(command) },
    );
  }

  listWorkflows(): Promise<WorkflowRunSnapshot[]> {
    return this.request("/workbench/workflows");
  }

  getJobReadiness(applicationId: string): Promise<JobReadinessSnapshot> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/job-review`,
    );
  }
  previewJobRequirements(
    input: RequirementsRequest,
  ): Promise<RequirementsPreview> {
    return this.request(
      `/applications/${encodeURIComponent(input.application_id)}/job-review/requirements/preview`,
      { method: "POST", body: JSON.stringify(input) },
    );
  }
  approveJobRequirements(
    input: RequirementsApproval,
  ): Promise<JobReadinessSnapshot> {
    return this.request(
      `/applications/${encodeURIComponent(input.application_id)}/job-review/requirements/approve`,
      { method: "POST", body: JSON.stringify(input) },
    );
  }
  previewJobQualification(
    input: QualificationRequest,
  ): Promise<QualificationPreview> {
    return this.request(
      `/applications/${encodeURIComponent(input.application_id)}/job-review/qualification/preview`,
      { method: "POST", body: JSON.stringify(input) },
    );
  }
  approveJobQualification(
    input: QualificationApproval,
  ): Promise<JobReadinessSnapshot> {
    return this.request(
      `/applications/${encodeURIComponent(input.application_id)}/job-review/qualification/approve`,
      { method: "POST", body: JSON.stringify(input) },
    );
  }
  previewJobResume(
    input: DocumentSelectionRequest,
  ): Promise<ReadinessSelectionPreview> {
    return this.request(
      `/applications/${encodeURIComponent(input.application_id)}/job-review/resume/preview`,
      { method: "POST", body: JSON.stringify(input) },
    );
  }
  approveJobResume(
    input: ReadinessResumeApproval,
  ): Promise<JobReadinessSnapshot> {
    return this.request(
      `/applications/${encodeURIComponent(input.application_id)}/job-review/resume/approve`,
      { method: "POST", body: JSON.stringify(input) },
    );
  }

  previewFinalSubmission(
    applicationId: string,
    request: FinalSubmissionRequest,
  ): Promise<FinalSubmissionPreview> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/final-submission/preview`,
      { method: "POST", body: JSON.stringify(request) },
    );
  }
  submitFinalApplication(
    applicationId: string,
    approval: FinalSubmissionApproval,
  ): Promise<FinalSubmissionResult> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/final-submission/submit`,
      { method: "POST", body: JSON.stringify(approval) },
      120_000,
    );
  }
  listFinalSubmissions(
    applicationId: string,
  ): Promise<FinalSubmissionResult[]> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/final-submission`,
    );
  }
  reconcileFinalSubmission(
    applicationId: string,
    receiptId: string,
  ): Promise<FinalSubmissionResult> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/final-submission/${encodeURIComponent(receiptId)}/reconcile`,
      { method: "POST" },
      120_000,
    );
  }
  listScheduledApplications(
    profileId: string,
    applicationId: string,
  ): Promise<ScheduledApplicationGrant[]> {
    return this.request(
      `/recurring/profiles/${encodeURIComponent(profileId)}/applications/${encodeURIComponent(applicationId)}/scheduled-authorities`,
    );
  }
  previewScheduledApplication(
    profileId: string,
    applicationId: string,
    command: ScheduledApplicationPreviewRequest,
  ): Promise<ScheduledApplicationReview> {
    return this.request(
      `/recurring/profiles/${encodeURIComponent(profileId)}/applications/${encodeURIComponent(applicationId)}/scheduled-authorities/preview`,
      { method: "POST", body: JSON.stringify(command) },
    );
  }
  approveScheduledApplication(
    profileId: string,
    applicationId: string,
    command: ScheduledApplicationApproval,
  ): Promise<ScheduledApplicationGrant> {
    return this.request(
      `/recurring/profiles/${encodeURIComponent(profileId)}/applications/${encodeURIComponent(applicationId)}/scheduled-authorities`,
      { method: "POST", body: JSON.stringify(command) },
    );
  }
  revokeScheduledApplication(
    profileId: string,
    applicationId: string,
    grantId: string,
    command: { expected_revision: number },
  ): Promise<ScheduledApplicationGrant> {
    return this.request(
      `/recurring/profiles/${encodeURIComponent(profileId)}/applications/${encodeURIComponent(applicationId)}/scheduled-authorities/${encodeURIComponent(grantId)}/revoke`,
      { method: "POST", body: JSON.stringify(command) },
    );
  }
  previewSavedBoardLaunch(
    applicationId: string,
  ): Promise<BoardApplicationPreview> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/board-launch`,
    );
  }
  executeSavedBoardLaunch(
    applicationId: string,
    approval: BoardApplicationApproval,
  ): Promise<SupervisedPortalRunSnapshot> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/board-launch`,
      { method: "POST", body: JSON.stringify(approval) },
      120_000,
    );
  }
  previewGreenhouseApplicationLaunch(
    applicationId: string,
  ): Promise<GreenhouseApplicationLaunchPreview> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/job-review/greenhouse-launch`,
    );
  }

  startGreenhouseApplicationLaunch(
    input: GreenhouseApplicationLaunchApproval,
  ): Promise<SupervisedPortalRunSnapshot> {
    return this.request(
      `/applications/${encodeURIComponent(input.application_id)}/job-review/greenhouse-launch`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }

  previewGreenhouseFormAction(
    input: GreenhouseFormActionRequest,
  ): Promise<GreenhouseFormActionPreview> {
    return this.request(
      `/applications/${encodeURIComponent(input.application_id)}/job-review/greenhouse-form-actions/preview`,
      { method: "POST", body: JSON.stringify(input) },
    );
  }

  executeGreenhouseFormAction(
    input: GreenhouseFormActionApproval,
  ): Promise<SupervisedPortalRunSnapshot> {
    return this.request(
      `/applications/${encodeURIComponent(input.application_id)}/job-review/greenhouse-form-actions/execute`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }

  listGreenhouseJobs(
    input: GreenhouseJobListInput,
  ): Promise<GreenhouseJobList> {
    return this.request(
      "/discovery/greenhouse/list",
      { method: "POST", body: JSON.stringify(input) },
      30_000,
    );
  }

  reviewGreenhouseJob(
    input: GreenhouseJobReviewInput,
  ): Promise<GreenhouseJobReview> {
    return this.request(
      "/discovery/greenhouse/review",
      { method: "POST", body: JSON.stringify(input) },
      30_000,
    );
  }

  importGreenhouseJob(
    input: GreenhouseJobImportInput,
  ): Promise<GreenhouseImportResult> {
    return this.request(
      "/discovery/greenhouse/import",
      { method: "POST", body: JSON.stringify(input) },
      30_000,
    );
  }

  listBrowserSessions(workflowId?: string): Promise<BrowserSessionSnapshot[]> {
    const query = workflowId
      ? `?workflow_id=${encodeURIComponent(workflowId)}`
      : "";
    return this.request(`/browser/sessions${query}`);
  }

  listBrowserProfiles(): Promise<BrowserProfileSnapshot[]> {
    return this.request("/browser/profiles");
  }

  previewBrowserProfileRetirement(
    engine: BrowserEngine,
    profileName: string,
  ): Promise<BrowserProfileRetirementPreview> {
    return this.request(
      `/browser/profiles/${encodeURIComponent(engine)}/${encodeURIComponent(profileName)}/retirement/preview`,
      { method: "POST" },
    );
  }

  approveBrowserProfileRetirement(
    preview: BrowserProfileRetirementPreview,
  ): Promise<BrowserProfileRetirementResult> {
    return this.request(
      `/browser/profiles/${encodeURIComponent(preview.engine)}/${encodeURIComponent(preview.profile_name)}/retirement/approve`,
      {
        method: "POST",
        body: JSON.stringify({
          engine: preview.engine,
          profile_name: preview.profile_name,
          expected_review_fingerprint: preview.review_fingerprint,
          confirmation_phrase: "RETIRE LOCAL BROWSER PROFILE",
        }),
      },
    );
  }

  previewBrowserProfileCleanup(
    engine: BrowserEngine,
    profileName: string,
    cleanupId: string,
  ): Promise<BrowserProfileCleanupPreview> {
    return this.request(
      `/browser/profiles/${encodeURIComponent(engine)}/${encodeURIComponent(profileName)}/cleanups/${encodeURIComponent(cleanupId)}/preview`,
      { method: "POST" },
    );
  }

  approveBrowserProfileCleanup(
    preview: BrowserProfileCleanupPreview,
  ): Promise<BrowserProfileCleanupResult> {
    return this.request(
      `/browser/profiles/${encodeURIComponent(preview.engine)}/${encodeURIComponent(preview.profile_name)}/cleanups/${encodeURIComponent(preview.cleanup_id)}/approve`,
      {
        method: "POST",
        body: JSON.stringify({
          engine: preview.engine,
          profile_name: preview.profile_name,
          cleanup_id: preview.cleanup_id,
          expected_review_fingerprint: preview.review_fingerprint,
          confirmation_phrase: "REMOVE ISOLATED PROFILE DATA",
        }),
      },
    );
  }

  previewBrowserFieldReconciliation(
    operationId: string,
    sessionId: string,
  ): Promise<BrowserFieldReconciliationPreview> {
    return this.request(
      `/browser/sessions/${encodeURIComponent(sessionId)}/field-reconciliations/${encodeURIComponent(operationId)}/preview`,
      { method: "POST" },
    );
  }

  approveBrowserFieldReconciliation(
    preview: BrowserFieldReconciliationPreview,
  ): Promise<BrowserFieldReconciliationResult> {
    return this.request(
      `/browser/sessions/${encodeURIComponent(preview.session_id)}/field-reconciliations/${encodeURIComponent(preview.operation_id)}/approve`,
      {
        method: "POST",
        body: JSON.stringify({
          operation_id: preview.operation_id,
          expected_review_fingerprint: preview.review_fingerprint,
          confirmation_phrase: "RECONCILE VERIFIED FIELD",
        }),
      },
    );
  }

  previewBrowserNavigationReconciliation(
    operationId: string,
    sessionId: string,
  ): Promise<BrowserNavigationReconciliationPreview> {
    return this.request(
      `/browser/sessions/${encodeURIComponent(sessionId)}/navigation-reconciliations/${encodeURIComponent(operationId)}/preview`,
      { method: "POST" },
    );
  }

  approveBrowserNavigationReconciliation(
    preview: BrowserNavigationReconciliationPreview,
  ): Promise<BrowserNavigationReconciliationResult> {
    return this.request(
      `/browser/sessions/${encodeURIComponent(preview.session_id)}/navigation-reconciliations/${encodeURIComponent(preview.operation_id)}/approve`,
      {
        method: "POST",
        body: JSON.stringify({
          operation_id: preview.operation_id,
          expected_review_fingerprint: preview.review_fingerprint,
          confirmation_phrase: "RECONCILE REVIEWED NAVIGATION",
        }),
      },
    );
  }

  previewBrowserUploadReconciliation(
    operationId: string,
    sessionId: string,
  ): Promise<BrowserUploadReconciliationPreview> {
    return this.request(
      `/browser/sessions/${encodeURIComponent(sessionId)}/upload-reconciliations/${encodeURIComponent(operationId)}/preview`,
      { method: "POST" },
    );
  }

  approveBrowserUploadReconciliation(
    preview: BrowserUploadReconciliationPreview,
  ): Promise<BrowserUploadReconciliationResult> {
    return this.request(
      `/browser/sessions/${encodeURIComponent(preview.session_id)}/upload-reconciliations/${encodeURIComponent(preview.operation_id)}/approve`,
      {
        method: "POST",
        body: JSON.stringify({
          operation_id: preview.operation_id,
          expected_review_fingerprint: preview.review_fingerprint,
          confirmation_phrase: "RECONCILE REVIEWED UPLOAD",
        }),
      },
    );
  }

  previewBrowserSubmissionReconciliation(
    operationId: string,
    sessionId: string,
  ): Promise<BrowserSubmissionReconciliationPreview> {
    return this.request(
      `/browser/sessions/${encodeURIComponent(sessionId)}/submission-reconciliations/${encodeURIComponent(operationId)}/preview`,
      { method: "POST" },
    );
  }

  approveBrowserSubmissionReconciliation(
    preview: BrowserSubmissionReconciliationPreview,
  ): Promise<BrowserSubmissionReconciliationResult> {
    return this.request(
      `/browser/sessions/${encodeURIComponent(preview.session_id)}/submission-reconciliations/${encodeURIComponent(preview.operation_id)}/approve`,
      {
        method: "POST",
        body: JSON.stringify({
          operation_id: preview.operation_id,
          expected_review_fingerprint: preview.review_fingerprint,
          confirmation_phrase: "RECONCILE CONFIRMED SUBMISSION",
        }),
      },
    );
  }

  getCandidateKnowledge(
    profileId: string,
  ): Promise<CandidateKnowledgeSnapshot> {
    return this.request(
      `/knowledge/profiles/${encodeURIComponent(profileId)}/snapshot`,
    );
  }

  createAnswer(
    profileId: string,
    input: AnswerLibraryInput,
  ): Promise<AnswerLibraryEntry> {
    return this.request(
      `/knowledge/profiles/${encodeURIComponent(profileId)}/answers`,
      {
        method: "POST",
        body: JSON.stringify({
          ...input,
          confirmation_phrase: "SAVE REVIEWED ANSWER",
        }),
      },
    );
  }

  updateAnswer(
    answerId: string,
    expectedRevision: number,
    input: AnswerLibraryInput,
  ): Promise<AnswerLibraryEntry> {
    return this.request(`/knowledge/answers/${encodeURIComponent(answerId)}`, {
      method: "PUT",
      body: JSON.stringify({
        ...input,
        expected_revision: expectedRevision,
        confirmation_phrase: "SAVE REVIEWED ANSWER",
      }),
    });
  }

  listAnswerRevisions(answerId: string): Promise<AnswerLibraryRevision[]> {
    return this.request(
      `/knowledge/answers/${encodeURIComponent(answerId)}/revisions`,
    );
  }

  draftApplicationAnswer(
    input: ApplicationAnswerDraftInput,
  ): Promise<ApplicationAnswer> {
    return this.request("/knowledge/application-answers/draft", {
      method: "POST",
      body: JSON.stringify(input),
    });
  }

  listApplicationAnswers(applicationId: string): Promise<ApplicationAnswer[]> {
    return this.request(
      `/knowledge/applications/${encodeURIComponent(applicationId)}/answers`,
    );
  }

  reviewApplicationAnswer(
    answerId: string,
    expectedRevision: number,
    input: ApplicationAnswerReviewInput,
  ): Promise<ApplicationAnswer> {
    return this.request(
      `/knowledge/application-answers/${encodeURIComponent(answerId)}/review`,
      {
        method: "PUT",
        body: JSON.stringify({
          ...input,
          expected_revision: expectedRevision,
          confirmation_phrase: "SAVE REVIEWED APPLICATION ANSWER",
        }),
      },
    );
  }

  promoteApplicationAnswer(
    answerId: string,
    expectedRevision: number,
  ): Promise<ApplicationAnswer> {
    return this.request(
      `/knowledge/application-answers/${encodeURIComponent(answerId)}/promote`,
      {
        method: "POST",
        body: JSON.stringify({
          expected_revision: expectedRevision,
          confirmation_phrase: "PROMOTE REVIEWED ANSWER",
        }),
      },
    );
  }

  previewApplicationFieldBinding(
    input: ApplicationFieldBindingPreviewInput,
  ): Promise<ApplicationFieldBindingPreview> {
    return this.request("/knowledge/application-field-bindings/preview", {
      method: "POST",
      body: JSON.stringify(input),
    });
  }

  approveApplicationFieldBinding(
    input: ApplicationFieldBindingPreviewInput,
    expectedAnswerRevision: number,
    reviewFingerprint: string,
    automationPermission: Exclude<FieldAutomationPermission, "PROHIBITED">,
  ): Promise<ApplicationFieldBinding> {
    return this.request("/knowledge/application-field-bindings", {
      method: "POST",
      body: JSON.stringify({
        ...input,
        expected_answer_revision: expectedAnswerRevision,
        review_fingerprint: reviewFingerprint,
        automation_permission: automationPermission,
        confirmation_phrase: "APPROVE FIELD BINDING",
      }),
    });
  }

  listApplicationFieldBindings(
    applicationId: string,
  ): Promise<ApplicationFieldBinding[]> {
    return this.request(
      `/knowledge/applications/${encodeURIComponent(applicationId)}/field-bindings`,
    );
  }

  async executeFullApplicationStep(
    input: FullApplicationStepApproval,
  ): Promise<FullApplicationStepResult> {
    validateStepApproval(input);
    const result = await this.request<FullApplicationStepResult>(
      `/applications/${encodeURIComponent(input.application_id)}/job-review/full-application/step`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
    requireStepResult(result, input);
    return result;
  }

  executeApplicationField(
    runId: string,
    bindingId: string,
    reviewPageFingerprint: string,
    greenhouseFormReviewFingerprint: string | null = null,
  ): Promise<ApplicationFieldExecution> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/field-executions`,
      {
        method: "POST",
        body: JSON.stringify({
          binding_id: bindingId,
          review_page_fingerprint: reviewPageFingerprint,
          greenhouse_form_review_fingerprint: greenhouseFormReviewFingerprint,
          confirmation_phrase: "EXECUTE APPROVED FIELD",
        }),
      },
      120_000,
    );
  }

  listApplicationFieldExecutions(
    applicationId: string,
  ): Promise<ApplicationFieldExecution[]> {
    return this.request(
      `/portals/supervised/applications/${encodeURIComponent(applicationId)}/field-executions`,
    );
  }

  reviewApplicationFieldCoverage(
    runId: string,
    applicationId: string,
  ): Promise<ApplicationFieldCoverageReview> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/applications/${encodeURIComponent(applicationId)}/field-coverage`,
    );
  }

  async importResume(
    profileId: string,
    filePath: string,
    input: CandidateDocumentImportInput,
  ): Promise<CandidateDocumentImportResult> {
    const data = await readFile(filePath);
    const form = new FormData();
    form.append("file", new Blob([data]), basename(filePath));
    form.append("kind", "RESUME");
    form.append("display_name", basename(filePath));
    form.append("variant_label", input.variant_label);
    form.append("job_family_tags", input.job_family_tags.join(","));
    form.append("is_primary", String(input.is_primary));
    const imported = await this.request<{
      extraction: CandidateDocumentImportResult["extraction"];
    }>(`/knowledge/profiles/${encodeURIComponent(profileId)}/documents`, {
      method: "POST",
      body: form,
    });
    return {
      snapshot: await this.getCandidateKnowledge(profileId),
      extraction: imported.extraction,
    };
  }

  previewDocumentSelection(
    input: DocumentSelectionRequest,
  ): Promise<DocumentSelectionPreview> {
    return this.request("/knowledge/documents/selection/preview", {
      method: "POST",
      body: JSON.stringify(input),
    });
  }

  approveDocumentSelection(
    input: DocumentSelectionRequest,
    documentVersionId: string,
    reviewFingerprint: string,
  ): Promise<DocumentSelectionAudit> {
    return this.request("/knowledge/documents/selection/approve", {
      method: "POST",
      body: JSON.stringify({
        ...input,
        document_version_id: documentVersionId,
        review_fingerprint: reviewFingerprint,
        confirmation_phrase: "SELECT REVIEWED DOCUMENT",
      }),
    });
  }

  reviewCandidateClaim(
    claimId: string,
    approved: boolean,
  ): Promise<CandidateClaim> {
    return this.request(
      `/knowledge/claims/${encodeURIComponent(claimId)}/review`,
      {
        method: "POST",
        body: JSON.stringify({
          approved,
          lock: approved,
          permitted_use: approved ? "APPLICATIONS" : "PROFILE_ONLY",
        }),
      },
    );
  }

  previewTailoredDocument(
    input: TailoredDocumentRequest,
  ): Promise<TailoredDocumentPreview> {
    return this.request("/knowledge/documents/tailored/preview", {
      method: "POST",
      body: JSON.stringify(input),
    });
  }

  generateTailoredDocument(
    input: TailoredDocumentRequest,
    reviewFingerprint: string,
  ): Promise<TailoredDocumentResult> {
    return this.request("/knowledge/documents/tailored/generate", {
      method: "POST",
      body: JSON.stringify({
        ...input,
        review_fingerprint: reviewFingerprint,
        confirmation_phrase: "APPROVE TAILORED DOCUMENT",
      }),
    });
  }

  async getDocumentContent(versionId: string): Promise<Uint8Array> {
    const response = await fetch(
      `${this.baseUrl}/knowledge/document-versions/${encodeURIComponent(versionId)}/content`,
      {
        headers: { "X-Job-Apply-Pro-Token": this.token },
        signal: AbortSignal.timeout(10_000),
      },
    );
    if (!response.ok) {
      const payload: unknown = await response.json().catch(() => null);
      const detail =
        typeof payload === "object" && payload !== null && "detail" in payload
          ? String(payload.detail)
          : `Local backend request failed with HTTP ${response.status}`;
      throw new BackendApiError(detail, response.status);
    }
    return new Uint8Array(await response.arrayBuffer());
  }

  async listCandidates(): Promise<CandidateSummary[]> {
    const items = await this.request<unknown>("/candidates");
    if (!Array.isArray(items)) {
      throw new TypeError("Candidate profile list is invalid.");
    }
    return items.map((item: unknown) => {
      if (
        typeof item !== "object" ||
        item === null ||
        !("id" in item) ||
        typeof item.id !== "string" ||
        item.id.length === 0 ||
        !("display_name" in item) ||
        typeof item.display_name !== "string" ||
        item.display_name.length === 0 ||
        item.display_name.length > 200
      ) {
        throw new TypeError("Candidate profile summary is invalid.");
      }
      return { id: item.id, display_name: item.display_name };
    });
  }

  createCandidate(input: CandidateProfileCreate): Promise<CandidateProfile> {
    return this.request("/candidates", {
      method: "POST",
      body: JSON.stringify(input),
    });
  }

  startMockWorkflow(input: MockWorkflowCreate): Promise<WorkflowRunSnapshot> {
    return this.request("/workbench/mock-workflows", {
      method: "POST",
      body: JSON.stringify(input),
    });
  }

  controlWorkflow(
    workflowId: string,
    action: WorkflowControlAction,
  ): Promise<WorkflowRunSnapshot> {
    return this.request(
      `/workbench/workflows/${encodeURIComponent(workflowId)}/controls`,
      {
        method: "POST",
        body: JSON.stringify({ action }),
      },
    );
  }

  listPortalRuns(): Promise<PortalRunSnapshot[]> {
    return this.request("/portals/runs");
  }

  listPortalCatalog(): Promise<PortalAdapterDefinition[]> {
    return this.request("/portals/catalog");
  }

  prepareReferencePortal(
    input: ReferencePortalRunCreate,
  ): Promise<PortalRunSnapshot> {
    return this.request(
      "/portals/reference/runs",
      {
        method: "POST",
        body: JSON.stringify(input),
      },
      120_000,
    );
  }

  confirmReferencePortal(
    runId: string,
    reviewFingerprint: string,
  ): Promise<PortalRunSnapshot> {
    return this.request(
      `/portals/runs/${encodeURIComponent(runId)}/confirm`,
      {
        method: "POST",
        body: JSON.stringify({
          review_fingerprint: reviewFingerprint,
          confirmation_phrase: "SUBMIT REFERENCE APPLICATION",
        }),
      },
      120_000,
    );
  }

  previewApplicationRoute(
    runId: string,
    controlKey: string,
    expectedPageFingerprint: string,
  ): Promise<ApplicationRoute> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/links/${encodeURIComponent(controlKey)}/application-route`,
      {
        method: "POST",
        body: JSON.stringify({
          expected_page_fingerprint: expectedPageFingerprint,
        }),
      },
      120_000,
    );
  }

  previewFullApplication(
    runId: string,
    expectedPageFingerprint: string,
  ): Promise<FullApplicationAssessment> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/full-application/preview`,
      {
        method: "POST",
        body: JSON.stringify({
          expected_page_fingerprint: expectedPageFingerprint,
        }),
      },
      120_000,
    );
  }

  reviewBoardAssessment(runId: string): Promise<SupervisedBoardAssessment> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/board-assessment`,
      { method: "GET" },
      120_000,
    );
  }
  getScheduledStepPolling(): Promise<ScheduledStepPollingStatus> {
    return this.request("/scheduled-steps/polling");
  }
  setScheduledStepPolling(
    input: ScheduledStepPollingUpdate,
  ): Promise<ScheduledStepPollingStatus> {
    return this.request("/scheduled-steps/polling", {
      method: "POST",
      body: JSON.stringify(input),
    });
  }
  getScheduledStepContext(
    applicationId: string,
  ): Promise<ScheduledStepContext> {
    return this.request(
      `/scheduled-steps/applications/${encodeURIComponent(applicationId)}/context`,
    );
  }
  createScheduledStepGrant(
    profileId: string,
    input: ScheduledStepGrantRequest,
  ): Promise<ScheduledStepGrant> {
    return this.request(
      `/scheduled-steps/profiles/${encodeURIComponent(profileId)}/grants`,
      { method: "POST", body: JSON.stringify(input) },
    );
  }
  listScheduledStepGrants(profileId: string): Promise<ScheduledStepGrant[]> {
    return this.request(
      `/scheduled-steps/profiles/${encodeURIComponent(profileId)}/grants`,
    );
  }
  listScheduledStepReports(profileId: string): Promise<ScheduledStepReport[]> {
    return this.request(
      `/scheduled-steps/profiles/${encodeURIComponent(profileId)}/reports`,
    );
  }
  revokeScheduledStepGrant(
    profileId: string,
    input: ScheduledStepCommand,
  ): Promise<ScheduledStepGrant> {
    return this.request(
      `/scheduled-steps/profiles/${encodeURIComponent(profileId)}/revoke`,
      { method: "POST", body: JSON.stringify(input) },
    );
  }
  runScheduledStepDue(
    profileId: string,
    input: ScheduledStepCommand,
  ): Promise<ScheduledStepReport> {
    return this.request(
      `/scheduled-steps/profiles/${encodeURIComponent(profileId)}/run-due`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }
  listSupervisedPortalRuns(): Promise<SupervisedPortalRunSnapshot[]> {
    return this.request("/portals/supervised/runs");
  }

  startSupervisedPortal(
    input: SupervisedPortalRunCreate,
  ): Promise<SupervisedPortalRunSnapshot> {
    return this.request(
      "/portals/supervised/runs",
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }

  captureSupervisedPortal(
    runId: string,
    priorPageFingerprint: string,
  ): Promise<SupervisedPortalRunSnapshot> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/capture`,
      {
        method: "POST",
        body: JSON.stringify({
          prior_page_fingerprint: priorPageFingerprint,
        }),
      },
      120_000,
    );
  }

  reviewLinkedInJobIdentity(runId: string): Promise<LinkedInJobIdentityReview> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/linkedin/job-identity`,
      { method: "GET" },
      120_000,
    );
  }

  reviewLinkedInJobPosting(runId: string): Promise<LinkedInJobPostingReview> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/linkedin/job-posting`,
      { method: "GET" },
      120_000,
    );
  }

  listApplicationAuthorities(
    applicationId: string,
  ): Promise<ApplicationAuthorization[]> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/authority`,
    );
  }
  previewApplicationAuthority(
    applicationId: string,
    input: ApplicationAuthorityPreviewRequest,
  ): Promise<ApplicationAuthorityContext> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/authority/preview`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }
  approveApplicationAuthority(
    applicationId: string,
    input: ApplicationAuthorityApproval,
  ): Promise<ApplicationAuthorization> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/authority`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }
  listApplicationAuthoritySteps(
    applicationId: string,
    authorizationId: string,
  ): Promise<ApplicationStepReceipt[]> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/authority/${encodeURIComponent(authorizationId)}/steps`,
    );
  }
  revokeApplicationAuthority(
    applicationId: string,
    authorizationId: string,
    expectedRevision: number,
  ): Promise<ApplicationAuthorization> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/authority/${encodeURIComponent(authorizationId)}/revoke`,
      {
        method: "POST",
        body: JSON.stringify({ expected_revision: expectedRevision }),
      },
    );
  }
  runApplicationAuthority(
    applicationId: string,
    authorizationId: string,
    expectedRevision: number,
  ): Promise<ApplicationRunReport> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/authority/${encodeURIComponent(authorizationId)}/run`,
      {
        method: "POST",
        body: JSON.stringify({ expected_revision: expectedRevision }),
      },
      3_660_000,
    );
  }
  getEmployerHandoffState(
    applicationId: string,
  ): Promise<EmployerHandoffState> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/employer-handoff`,
    );
  }
  previewEmployerHandoff(
    applicationId: string,
    input: EmployerHandoffPreviewRequest,
  ): Promise<EmployerHandoffAdmission> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/employer-handoff/preview`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }
  launchEmployerHandoff(
    applicationId: string,
    admissionId: string,
    input: EmployerHandoffApproval,
  ): Promise<SupervisedPortalRunSnapshot> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/employer-handoff/${encodeURIComponent(admissionId)}/launch`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }
  previewEmployerBinding(
    applicationId: string,
    admissionId: string,
    input: EmployerIdentityReviewRequest,
  ): Promise<EmployerDestinationBinding> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/employer-handoff/${encodeURIComponent(admissionId)}/binding-preview`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }
  approveEmployerBinding(
    applicationId: string,
    bindingId: string,
    input: EmployerBindingApproval,
  ): Promise<EmployerDestinationBinding> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/employer-handoff/bindings/${encodeURIComponent(bindingId)}/approve`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }
  revokeEmployerBinding(
    applicationId: string,
    bindingId: string,
    input: EmployerBindingRevocation,
  ): Promise<EmployerDestinationBinding> {
    return this.request(
      `/applications/${encodeURIComponent(applicationId)}/employer-handoff/bindings/${encodeURIComponent(bindingId)}/revoke`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }

  reviewBoardSavedSource(runId: string): Promise<BoardSourceReview> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/board/saved-source`,
      { method: "GET" },
      120_000,
    );
  }

  importBoardJob(
    runId: string,
    input: BoardJobImportInput,
  ): Promise<BoardImportResult> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/board/import`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }

  reviewLinkedInSavedSource(runId: string): Promise<LinkedInSavedJobReview> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/linkedin/saved-source`,
      { method: "GET" },
      120_000,
    );
  }

  importLinkedInJob(
    runId: string,
    input: LinkedInJobImportInput,
  ): Promise<LinkedInImportResult> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/linkedin/import`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }

  previewSupervisedPortalLinkNavigation(
    runId: string,
    controlKey: string,
    expectedPageFingerprint: string,
  ): Promise<SupervisedPortalLinkNavigationPreview> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/links/${encodeURIComponent(controlKey)}/navigation/preview`,
      {
        method: "POST",
        body: JSON.stringify({
          expected_page_fingerprint: expectedPageFingerprint,
        }),
      },
      120_000,
    );
  }

  approveSupervisedPortalLinkNavigation(
    preview: SupervisedPortalLinkNavigationPreview,
  ): Promise<SupervisedPortalRunSnapshot> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(preview.run_id)}/links/${encodeURIComponent(preview.control_key)}/navigation/approve`,
      {
        method: "POST",
        body: JSON.stringify({
          expected_review_fingerprint: preview.review_fingerprint,
          confirmation_phrase: "NAVIGATE REVIEWED LINK",
        }),
      },
      120_000,
    );
  }

  submitSupervisedPortal(
    runId: string,
    reviewFingerprint: string,
    greenhouseFormReviewFingerprint: string | null = null,
  ): Promise<SupervisedPortalRunSnapshot> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/submit`,
      {
        method: "POST",
        body: JSON.stringify({
          review_fingerprint: reviewFingerprint,
          greenhouse_form_review_fingerprint: greenhouseFormReviewFingerprint,
          confirmation_phrase: "SUBMIT APPLICATION",
        }),
      },
      120_000,
    );
  }

  stopSupervisedPortal(runId: string): Promise<SupervisedPortalRunSnapshot> {
    return this.request(
      `/portals/supervised/runs/${encodeURIComponent(runId)}/stop`,
      { method: "POST" },
      120_000,
    );
  }

  listChallengeSessions(
    workflowId?: string,
  ): Promise<ChallengeSessionSnapshot[]> {
    const query = workflowId
      ? `?workflow_id=${encodeURIComponent(workflowId)}`
      : "";
    return this.request(`/challenges/sessions${query}`);
  }

  detectChallenge(
    input: ChallengeSessionCreate,
  ): Promise<ChallengeSessionSnapshot> {
    return this.request(
      "/challenges/detect",
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }

  getChallengeSuggestions(
    sessionId: string,
  ): Promise<ChallengeAnswerSuggestion[]> {
    return this.request(
      `/challenges/sessions/${encodeURIComponent(sessionId)}/suggestions`,
    );
  }

  getChallengeModelRoutes(sessionId: string): Promise<ChallengeModelRoute[]> {
    return this.request(
      `/challenges/sessions/${encodeURIComponent(sessionId)}/model-routes`,
    );
  }

  refreshChallenge(sessionId: string): Promise<ChallengeSessionSnapshot> {
    return this.request(
      `/challenges/sessions/${encodeURIComponent(sessionId)}/refresh`,
      { method: "POST" },
      120_000,
    );
  }

  answerChallenge(
    sessionId: string,
    input: ChallengeAnswerCommand,
  ): Promise<ChallengeSessionSnapshot> {
    return this.request(
      `/challenges/sessions/${encodeURIComponent(sessionId)}/answers`,
      { method: "POST", body: JSON.stringify(input) },
      120_000,
    );
  }

  completeChallenge(
    sessionId: string,
    reviewFingerprint: string,
  ): Promise<ChallengeSessionSnapshot> {
    return this.request(
      `/challenges/sessions/${encodeURIComponent(sessionId)}/complete`,
      {
        method: "POST",
        body: JSON.stringify({
          review_fingerprint: reviewFingerprint,
          confirmation_phrase: "COMPLETE CHALLENGE",
        }),
      },
      120_000,
    );
  }

  completeChallengeIntervention(
    sessionId: string,
    priorFingerprint: string,
  ): Promise<ChallengeSessionSnapshot> {
    return this.request(
      `/challenges/sessions/${encodeURIComponent(sessionId)}/intervention-complete`,
      {
        method: "POST",
        body: JSON.stringify({ prior_fingerprint: priorFingerprint }),
      },
      120_000,
    );
  }

  listIntegrationHealth(): Promise<IntegrationHealth[]> {
    return this.request("/communications/integrations");
  }

  getProviderConfigurationStatus(): Promise<ProviderConfigurationStatus> {
    return this.request("/communications/configuration");
  }

  validateProviderConfiguration(
    configurationJson: string,
  ): Promise<ProviderConfigurationStatus> {
    return this.request("/communications/configuration/validate", {
      method: "POST",
      body: JSON.stringify({ configuration_json: configurationJson }),
    });
  }

  importProviderConfiguration(
    configurationJson: string,
  ): Promise<ProviderConfigurationStatus> {
    return this.request("/communications/configuration/import", {
      method: "POST",
      body: JSON.stringify({ configuration_json: configurationJson }),
    });
  }

  clearProviderConfiguration(): Promise<ProviderConfigurationStatus> {
    return this.request("/communications/configuration", { method: "DELETE" });
  }

  startProviderAuthorization(
    provider: IntegrationProvider,
  ): Promise<OAuthAuthorizationRequest> {
    return this.request(
      `/communications/oauth/${encodeURIComponent(provider)}/start`,
      { method: "POST" },
    );
  }

  revokeProviderAuthorization(
    provider: IntegrationProvider,
  ): Promise<OAuthAuthorizationState> {
    return this.request(
      `/communications/oauth/${encodeURIComponent(provider)}/revoke`,
      { method: "POST" },
    );
  }

  syncProviderMessages(
    provider: IntegrationProvider,
  ): Promise<ProviderMessageSyncResult> {
    return this.request(
      `/communications/providers/${encodeURIComponent(provider)}/messages/sync`,
      { method: "POST" },
      120_000,
    );
  }

  syncProviderCalendar(
    provider: IntegrationProvider,
  ): Promise<ProviderCalendarSyncResult> {
    return this.request(
      `/communications/providers/${encodeURIComponent(provider)}/calendar/sync`,
      { method: "POST" },
      120_000,
    );
  }

  listSyncedCalendarEvents(): Promise<SyncedCalendarEvent[]> {
    return this.request("/communications/calendar/events");
  }

  createCalendarPlan(
    input: CalendarMutationCreate,
  ): Promise<CalendarMutationPlan> {
    return this.request("/communications/calendar/plans", {
      method: "POST",
      body: JSON.stringify(input),
    });
  }

  getCalendarPlan(id: string): Promise<CalendarMutationPlan> {
    return this.request(
      `/communications/calendar/plans/${encodeURIComponent(id)}`,
    );
  }

  executeCalendarPlan(
    id: string,
    confirmation: {
      fingerprint: string;
      idempotency_key: string;
      confirmed_by: "desktop-user";
    },
  ): Promise<CommunicationMutationAudit> {
    return this.request(
      `/communications/calendar/plans/${encodeURIComponent(id)}/execute`,
      {
        method: "POST",
        body: JSON.stringify(confirmation),
      },
      30_000,
    );
  }

  listCommunicationRecords(): Promise<CommunicationRecord[]> {
    return this.request("/communications/records");
  }

  listCommunicationDrafts(): Promise<OutboundDraft[]> {
    return this.request("/communications/drafts");
  }

  getCommunicationDraft(id: string): Promise<OutboundDraft> {
    return this.request(`/communications/drafts/${encodeURIComponent(id)}`);
  }

  createCommunicationDraft(
    input: CommunicationDraftCreate,
  ): Promise<OutboundDraft> {
    return this.request("/communications/drafts", {
      method: "POST",
      body: JSON.stringify(input),
    });
  }

  sendCommunicationDraft(
    id: string,
    confirmation: {
      fingerprint: string;
      idempotency_key: string;
      confirmed_by: "desktop-user";
    },
  ): Promise<CommunicationMutationAudit> {
    return this.request(
      `/communications/drafts/${encodeURIComponent(id)}/send`,
      {
        method: "POST",
        body: JSON.stringify(confirmation),
      },
    );
  }

  listCommunicationAudits(): Promise<CommunicationMutationAudit[]> {
    return this.request("/communications/mutation-audits");
  }

  listFollowUps(): Promise<FollowUp[]> {
    return this.request("/communications/follow-ups");
  }

  getDailyCommunicationSummary(): Promise<DailyCommunicationSummary> {
    return this.request("/communications/daily-summary");
  }

  getOperationsDashboard(): Promise<OperationsDashboard> {
    return this.request("/operations/dashboard");
  }

  listMediaCleanup(): Promise<MediaCleanupListResponse> {
    return this.request("/ai/media-cleanup");
  }

  retryMediaCleanup(): Promise<MediaCleanupListResponse> {
    return this.request("/ai/media-cleanup/retry", { method: "POST" }, 120_000);
  }

  resolveMediaCleanup(
    id: string,
    expectedUpdatedAt: string,
    confirmation: string,
  ): Promise<MediaCleanupListResponse> {
    return this.request(`/ai/media-cleanup/${encodeURIComponent(id)}/resolve`, {
      method: "POST",
      body: JSON.stringify({
        expected_updated_at: expectedUpdatedAt,
        confirmation,
      }),
    });
  }

  listBackups(): Promise<BackupManifest[]> {
    return this.request("/operations/backups");
  }

  listBackupSchedules(): Promise<BackupSchedule[]> {
    return this.request("/operations/backup-schedules");
  }

  createBackup(label: string): Promise<BackupManifest> {
    return this.request("/operations/backups", {
      method: "POST",
      body: JSON.stringify({
        label,
        categories: ["DATABASE", "DOCUMENTS"],
      }),
    });
  }

  createBackupSchedule(
    label: string,
    intervalHours: number,
  ): Promise<BackupSchedule> {
    return this.request("/operations/backup-schedules", {
      method: "POST",
      body: JSON.stringify({
        label,
        categories: ["DATABASE", "DOCUMENTS"],
        interval_hours: intervalHours,
        enabled: true,
      }),
    });
  }

  runDueBackupSchedules(signal?: AbortSignal): Promise<BackupManifest[]> {
    return this.request(
      "/operations/backup-schedules/run-due",
      {
        method: "POST",
        ...(signal ? { signal } : {}),
      },
      120_000,
    );
  }

  verifyBackup(backupId: string): Promise<BackupVerification> {
    return this.request(
      `/operations/backups/${encodeURIComponent(backupId)}/verify`,
      { method: "POST" },
    );
  }

  stageRestore(backupId: string): Promise<RestorePlan> {
    return this.request(
      `/operations/backups/${encodeURIComponent(backupId)}/restore-plans`,
      {
        method: "POST",
        body: JSON.stringify({ categories: ["DATABASE", "DOCUMENTS"] }),
      },
      120_000,
    );
  }

  listHelpTopics(): Promise<HelpTopic[]> {
    return this.request("/operations/help");
  }

  getSupportDiagnostics(): Promise<SupportDiagnostics> {
    return this.request("/operations/diagnostics", {}, 30_000);
  }

  private async request<T>(
    path: string,
    init: RequestInit = {},
    timeoutMs = 10_000,
  ): Promise<T> {
    const isForm = init.body instanceof FormData;
    const timeout = new AbortController();
    const timer = setTimeout(() => timeout.abort(), timeoutMs);
    try {
      const response = await fetch(`${this.baseUrl}${path}`, {
        ...init,
        headers: {
          ...(isForm ? {} : { "Content-Type": "application/json" }),
          "X-Job-Apply-Pro-Token": this.token,
          ...init.headers,
        },
        signal: init.signal
          ? AbortSignal.any([init.signal, timeout.signal])
          : timeout.signal,
      });
      if (!response.ok) {
        const payload: unknown = await response.json().catch(() => null);
        const detail =
          typeof payload === "object" && payload !== null && "detail" in payload
            ? String(payload.detail)
            : `Local backend request failed with HTTP ${response.status}`;
        throw new BackendApiError(detail, response.status);
      }
      return (await response.json()) as T;
    } finally {
      clearTimeout(timer);
    }
  }
}
