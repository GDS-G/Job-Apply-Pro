import type {
  FinalSubmissionReviewInput,
  FinalSubmissionSubmitInput,
  FinalSubmissionReceiptInput,
  ScheduledApplicationScope,
  ScheduledApplicationReviewScope,
  ScheduleApplicationInput,
  RevokeScheduledApplicationInput,
} from "@job-apply-pro/contracts";
import type { BoardApplicationReview } from "@job-apply-pro/contracts";
import type { EmployerNativeStepInput } from "@job-apply-pro/contracts";
import type {
  ApplicationAuthorityScope,
  ApplicationAuthorityReview,
  ApplicationAuthorityApproveInput,
  ApplicationAuthorityCommandInput,
  ApplicationAuthorityStepsInput,
} from "@job-apply-pro/contracts";
import type {
  CapturedSearchReviewCommand,
  SearchPolicyReference,
  AccountBindingUpdate,
  SearchPolicyUpdate,
} from "@job-apply-pro/contracts";
import type {
  EmployerOpenInput,
  EmployerBindInput,
  EmployerRevokeInput,
} from "@job-apply-pro/contracts";
import type { ScheduleUpdate, BudgetUpdate } from "@job-apply-pro/contracts";
import { contextBridge, ipcRenderer } from "electron";

import type {
  ApplicationAnswerDraftInput,
  ApplicationAnswerReviewInput,
  ApplicationFieldBindingPreviewInput,
  FieldAutomationPermission,
  AnswerLibraryInput,
  BackendRuntimeStatus,
  BrowserEngine,
  CalendarMutationCreate,
  CandidateDocumentImportInput,
  DesktopNotificationDestination,
  DesktopNotificationStatus,
  DesktopUpdateStatus,
  DocumentSelectionRequest,
  CandidateProfileCreate,
  ChallengeAnswerCommand,
  ChallengeSessionCreate,
  GreenhouseJobImportInput,
  GreenhouseApplicationLaunchInput,
  GreenhouseFormActionInput,
  GreenhouseJobListInput,
  GreenhouseJobReviewInput,
  IntegrationProvider,
  BoardLocalSaveInput,
  LinkedInLocalSaveInput,
  CommunicationDraftCreate,
  MockWorkflowCreate,
  ReferencePortalRunCreate,
  SupervisedPortalRunCreate,
  TailoredDocumentRequest,
  WorkflowControlAction,
  RequirementsRequest,
  QualificationRequest,
  ReadinessRequirementsApprovalInput,
  ReadinessQualificationApprovalInput,
  ReadinessResumeApprovalInput,
} from "@job-apply-pro/contracts";

contextBridge.exposeInMainWorld("jobApplyPro", {
  platform: process.platform,
  versions: {
    electron: process.versions.electron,
    chrome: process.versions.chrome,
    node: process.versions.node,
  },
  workbench: {
    listRecurringPreparations: (profileId: string) =>
      ipcRenderer.invoke("recurring-preparation:list", profileId),
    prepareRecurringListing: (
      profileId: string,
      command: import("@job-apply-pro/contracts").RecurringPreparationCommand,
    ) =>
      ipcRenderer.invoke("recurring-preparation:prepare", profileId, command),
    listRecurringSearches: (profileId: string) =>
      ipcRenderer.invoke("recurring-search:list", profileId),
    reviewRecurringSearch: (
      profileId: string,
      command: import("@job-apply-pro/contracts").RecurringSearchCommand,
    ) => ipcRenderer.invoke("recurring-search:review", profileId, command),
    controlRecurringSearch: (
      profileId: string,
      grantId: string,
      command: import("@job-apply-pro/contracts").RecurringSearchControl,
    ) =>
      ipcRenderer.invoke(
        "recurring-search:control",
        profileId,
        grantId,
        command,
      ),
    listRecurringSearchOccurrences: (profileId: string, grantId: string) =>
      ipcRenderer.invoke("recurring-search:occurrences", profileId, grantId),
    cancelRecurringSearchReview: (profileId: string) =>
      ipcRenderer.invoke("recurring-search:cancel", profileId),

    reviewAndOpenProviderSetup: (
      profile: string,
      provider: import("@job-apply-pro/contracts").SetupProvider,
    ) => ipcRenderer.invoke("provider-setup:open", profile, provider),
    listProviderSetupSessions: (
      profile: string,
      provider: import("@job-apply-pro/contracts").SetupProvider,
    ) => ipcRenderer.invoke("provider-setup:list", profile, provider),
    closeProviderSetup: (profile: string, session: string) =>
      ipcRenderer.invoke("provider-setup:close", profile, session),
    cancelProviderSetupReview: (profile: string) =>
      ipcRenderer.invoke("provider-setup:cancel", profile),
    listSearchExecutions: (profileId: string) =>
      ipcRenderer.invoke("search-execution:list", profileId),
    reviewAndOpenSearch: (
      profileId: string,
      reference: SearchPolicyReference,
    ) => ipcRenderer.invoke("search-execution:open", profileId, reference),
    reviewAndCaptureSearch: (profileId: string, executionId: string) =>
      ipcRenderer.invoke("search-execution:capture", profileId, executionId),
    closeSearchExecution: (profileId: string, executionId: string) =>
      ipcRenderer.invoke("search-execution:close", profileId, executionId),
    cancelSearchExecutionReview: (profileId: string) =>
      ipcRenderer.invoke("search-execution:cancel", profileId),

    getRuntimeCapabilities: () =>
      ipcRenderer.invoke("runtime-capabilities:get"),
    saveRuntimeCapabilitiesReviewed: (
      command: import("@job-apply-pro/contracts").RuntimeCapabilityUpdate,
    ) => ipcRenderer.invoke("runtime-capabilities:save", command),
    cancelRuntimeCapabilityReview: () =>
      ipcRenderer.invoke("runtime-capabilities:cancel"),
    reviewCapturedSearch: (
      profileId: string,
      command: CapturedSearchReviewCommand,
    ) => ipcRenderer.invoke("search:captured-results", profileId, command),
    getSearchConfiguration: (profileId: string) =>
      ipcRenderer.invoke("search:get", profileId),
    saveAccountBinding: (profileId: string, command: AccountBindingUpdate) =>
      ipcRenderer.invoke("search:binding", profileId, command),
    saveSearchPolicy: (profileId: string, command: SearchPolicyUpdate) =>
      ipcRenderer.invoke("search:policy", profileId, command),
    cancelSearchConfigurationReview: (profileId: string) =>
      ipcRenderer.invoke("search:cancel-review", profileId),
    getRecurringConfiguration: (profileId: string) =>
      ipcRenderer.invoke("recurring:get", profileId),
    saveRecurringSchedule: (profileId: string, command: ScheduleUpdate) =>
      ipcRenderer.invoke("recurring:schedule", profileId, command),
    saveRecurringBudget: (profileId: string, command: BudgetUpdate) =>
      ipcRenderer.invoke("recurring:budget", profileId, command),
    getStatus: () => ipcRenderer.invoke("workbench:get-status"),
    listWorkflows: () => ipcRenderer.invoke("workbench:list-workflows"),
    getJobReadiness: (applicationId: string) =>
      ipcRenderer.invoke("job-readiness:get", applicationId),
    previewJobRequirements: (input: RequirementsRequest) =>
      ipcRenderer.invoke("job-readiness:requirements-preview", input),
    approveJobRequirements: (input: ReadinessRequirementsApprovalInput) =>
      ipcRenderer.invoke("job-readiness:requirements-approve", input),
    previewJobQualification: (input: QualificationRequest) =>
      ipcRenderer.invoke("job-readiness:qualification-preview", input),
    approveJobQualification: (input: ReadinessQualificationApprovalInput) =>
      ipcRenderer.invoke("job-readiness:qualification-approve", input),
    previewJobResume: (input: DocumentSelectionRequest) =>
      ipcRenderer.invoke("job-readiness:resume-preview", input),
    approveJobResume: (input: ReadinessResumeApprovalInput) =>
      ipcRenderer.invoke("job-readiness:resume-approve", input),
    previewFinalSubmissionReviewed: (input: FinalSubmissionReviewInput) =>
      ipcRenderer.invoke("final-submission:preview", input),
    submitFinalApplicationReviewed: (input: FinalSubmissionSubmitInput) =>
      ipcRenderer.invoke("final-submission:submit-reviewed", input),
    listFinalSubmissions: (input: ApplicationAuthorityScope) =>
      ipcRenderer.invoke("final-submission:list", input),
    reconcileFinalSubmission: (input: FinalSubmissionReceiptInput) =>
      ipcRenderer.invoke("final-submission:reconcile", input),
    cancelFinalSubmissionReview: (input: FinalSubmissionReviewInput) =>
      ipcRenderer.invoke("final-submission:cancel-review", input),
    listScheduledApplications: (input: ScheduledApplicationScope) =>
      ipcRenderer.invoke("scheduled-applications:list", input),
    approveScheduledApplication: (input: ScheduleApplicationInput) =>
      ipcRenderer.invoke("scheduled-applications:approve", input),
    revokeScheduledApplication: (input: RevokeScheduledApplicationInput) =>
      ipcRenderer.invoke("scheduled-applications:revoke", input),
    cancelScheduledApplicationReview: (
      input: ScheduledApplicationReviewScope,
    ) => ipcRenderer.invoke("scheduled-applications:cancel-review", input),
    reviewSavedBoardLaunch: (input: BoardApplicationReview) =>
      ipcRenderer.invoke("board-launch:review", input),
    cancelSavedBoardLaunchReview: (input: BoardApplicationReview) =>
      ipcRenderer.invoke("board-launch:cancel", input),
    previewGreenhouseApplicationLaunch: (applicationId: string) =>
      ipcRenderer.invoke("greenhouse-application:preview", applicationId),
    startGreenhouseApplicationLaunch: (
      input: GreenhouseApplicationLaunchInput,
    ) => ipcRenderer.invoke("greenhouse-application:start", input),
    executeGreenhouseFormAction: (input: GreenhouseFormActionInput) =>
      ipcRenderer.invoke("greenhouse-form-action:execute", input),
    listGreenhouseJobs: (input: GreenhouseJobListInput) =>
      ipcRenderer.invoke("discovery:greenhouse-list", input),
    reviewGreenhouseJob: (input: GreenhouseJobReviewInput) =>
      ipcRenderer.invoke("discovery:greenhouse-review", input),
    importGreenhouseJob: (input: GreenhouseJobImportInput) =>
      ipcRenderer.invoke("discovery:greenhouse-import", input),
    listBrowserSessions: (workflowId?: string) =>
      ipcRenderer.invoke("workbench:list-browser-sessions", workflowId),
    listBrowserProfiles: () =>
      ipcRenderer.invoke("workbench:list-browser-profiles"),
    retireBrowserProfile: (engine: BrowserEngine, profileName: string) =>
      ipcRenderer.invoke(
        "workbench:retire-browser-profile",
        engine,
        profileName,
      ),
    cleanupBrowserProfile: (
      engine: BrowserEngine,
      profileName: string,
      cleanupId: string,
    ) =>
      ipcRenderer.invoke(
        "workbench:cleanup-browser-profile",
        engine,
        profileName,
        cleanupId,
      ),
    reconcileBrowserField: (operationId: string, sessionId: string) =>
      ipcRenderer.invoke(
        "workbench:reconcile-browser-field",
        operationId,
        sessionId,
      ),
    reconcileBrowserNavigation: (operationId: string, sessionId: string) =>
      ipcRenderer.invoke(
        "workbench:reconcile-browser-navigation",
        operationId,
        sessionId,
      ),
    reconcileBrowserUpload: (operationId: string, sessionId: string) =>
      ipcRenderer.invoke(
        "workbench:reconcile-browser-upload",
        operationId,
        sessionId,
      ),
    reconcileBrowserSubmission: (operationId: string, sessionId: string) =>
      ipcRenderer.invoke(
        "workbench:reconcile-browser-submission",
        operationId,
        sessionId,
      ),
    getCandidateKnowledge: (profileId: string) =>
      ipcRenderer.invoke("knowledge:get", profileId),
    selectAndImportResume: (
      profileId: string,
      input: CandidateDocumentImportInput,
    ) => ipcRenderer.invoke("knowledge:import-resume", profileId, input),
    previewDocumentSelection: (input: DocumentSelectionRequest) =>
      ipcRenderer.invoke("knowledge:preview-selection", input),
    approveDocumentSelection: (
      input: DocumentSelectionRequest,
      documentVersionId: string,
      reviewFingerprint: string,
    ) =>
      ipcRenderer.invoke(
        "knowledge:approve-selection",
        input,
        documentVersionId,
        reviewFingerprint,
      ),
    reviewCandidateClaim: (claimId: string, approved: boolean) =>
      ipcRenderer.invoke("knowledge:review-claim", claimId, approved),
    createAnswer: (profileId: string, input: AnswerLibraryInput) =>
      ipcRenderer.invoke("knowledge:create-answer", profileId, input),
    updateAnswer: (
      answerId: string,
      expectedRevision: number,
      input: AnswerLibraryInput,
    ) =>
      ipcRenderer.invoke(
        "knowledge:update-answer",
        answerId,
        expectedRevision,
        input,
      ),
    listAnswerRevisions: (answerId: string) =>
      ipcRenderer.invoke("knowledge:list-answer-revisions", answerId),
    draftApplicationAnswer: (input: ApplicationAnswerDraftInput) =>
      ipcRenderer.invoke("knowledge:draft-application-answer", input),
    listApplicationAnswers: (applicationId: string) =>
      ipcRenderer.invoke("knowledge:list-application-answers", applicationId),
    reviewApplicationAnswer: (
      answerId: string,
      expectedRevision: number,
      input: ApplicationAnswerReviewInput,
    ) =>
      ipcRenderer.invoke(
        "knowledge:review-application-answer",
        answerId,
        expectedRevision,
        input,
      ),
    promoteApplicationAnswer: (answerId: string, expectedRevision: number) =>
      ipcRenderer.invoke(
        "knowledge:promote-application-answer",
        answerId,
        expectedRevision,
      ),
    previewApplicationFieldBinding: (
      input: ApplicationFieldBindingPreviewInput,
    ) => ipcRenderer.invoke("knowledge:preview-field-binding", input),
    approveApplicationFieldBinding: (
      input: ApplicationFieldBindingPreviewInput,
      expectedAnswerRevision: number,
      reviewFingerprint: string,
      automationPermission: Exclude<FieldAutomationPermission, "PROHIBITED">,
    ) =>
      ipcRenderer.invoke(
        "knowledge:approve-field-binding",
        input,
        expectedAnswerRevision,
        reviewFingerprint,
        automationPermission,
      ),
    listApplicationFieldBindings: (applicationId: string) =>
      ipcRenderer.invoke("knowledge:list-field-bindings", applicationId),
    executeApplicationField: (
      runId: string,
      bindingId: string,
      reviewPageFingerprint: string,
      greenhouseFormReviewFingerprint: string | null,
      applicationId: string,
      controlKey: string,
    ) =>
      ipcRenderer.invoke(
        "portals:execute-application-field",
        runId,
        bindingId,
        reviewPageFingerprint,
        greenhouseFormReviewFingerprint,
        applicationId,
        controlKey,
      ),
    listApplicationFieldExecutions: (applicationId: string) =>
      ipcRenderer.invoke(
        "portals:list-application-field-executions",
        applicationId,
      ),
    reviewApplicationFieldCoverage: (runId: string, applicationId: string) =>
      ipcRenderer.invoke(
        "portals:review-application-field-coverage",
        runId,
        applicationId,
      ),
    previewTailoredDocument: (input: TailoredDocumentRequest) =>
      ipcRenderer.invoke("knowledge:preview-tailored", input),
    generateTailoredDocument: (
      input: TailoredDocumentRequest,
      reviewFingerprint: string,
    ) =>
      ipcRenderer.invoke(
        "knowledge:generate-tailored",
        input,
        reviewFingerprint,
      ),
    listCandidates: () => ipcRenderer.invoke("workbench:list-candidates"),
    createCandidate: (input: CandidateProfileCreate) =>
      ipcRenderer.invoke("workbench:create-candidate", input),
    startMockWorkflow: (input: MockWorkflowCreate) =>
      ipcRenderer.invoke("workbench:start-mock", input),
    controlWorkflow: (workflowId: string, action: WorkflowControlAction) =>
      ipcRenderer.invoke("workbench:control", workflowId, action),
    listPortalRuns: () => ipcRenderer.invoke("portals:list-runs"),
    listPortalCatalog: () => ipcRenderer.invoke("portals:list-catalog"),
    prepareReferencePortal: (input: ReferencePortalRunCreate) =>
      ipcRenderer.invoke("portals:prepare-reference", input),
    confirmReferencePortal: (runId: string, reviewFingerprint: string) =>
      ipcRenderer.invoke("portals:confirm-reference", runId, reviewFingerprint),
    previewApplicationRoute: (
      runId: string,
      controlKey: string,
      fingerprint: string,
    ) =>
      ipcRenderer.invoke(
        "portals:preview-application-route",
        runId,
        controlKey,
        fingerprint,
      ),
    previewFullApplication: (runId: string, fingerprint: string) =>
      ipcRenderer.invoke(
        "portals:preview-full-application",
        runId,
        fingerprint,
      ),
    reviewBoardAssessment: (runId: string) =>
      ipcRenderer.invoke("portals:review-board-assessment", runId),
    getScheduledStepPolling: () =>
      ipcRenderer.invoke("scheduled-steps:polling-status"),
    setScheduledStepPolling: (enabled: boolean, revision: number) =>
      ipcRenderer.invoke("scheduled-steps:polling-set", enabled, revision),
    listScheduledStepGrants: (profileId: string) =>
      ipcRenderer.invoke("scheduled-steps:grants", profileId),
    listScheduledStepReports: (profileId: string) =>
      ipcRenderer.invoke("scheduled-steps:reports", profileId),
    revokeScheduledStepGrant: (
      profileId: string,
      grantId: string,
      revision: number,
    ) =>
      ipcRenderer.invoke(
        "scheduled-steps:revoke",
        profileId,
        grantId,
        revision,
      ),
    runScheduledStepDue: (
      profileId: string,
      grantId: string,
      revision: number,
    ) =>
      ipcRenderer.invoke(
        "scheduled-steps:run-due",
        profileId,
        grantId,
        revision,
      ),
    listSupervisedPortalRuns: () =>
      ipcRenderer.invoke("portals:list-supervised"),
    startSupervisedPortal: (input: SupervisedPortalRunCreate) =>
      ipcRenderer.invoke("portals:start-supervised", input),
    captureSupervisedPortal: (runId: string, priorPageFingerprint: string) =>
      ipcRenderer.invoke(
        "portals:capture-supervised",
        runId,
        priorPageFingerprint,
      ),
    reviewLinkedInJobIdentity: (runId: string) =>
      ipcRenderer.invoke("portals:review-linkedin-job-identity", runId),
    listApplicationAuthorities: (input: ApplicationAuthorityScope) =>
      ipcRenderer.invoke("application-authority:list", input),
    listApplicationAuthoritySteps: (input: ApplicationAuthorityStepsInput) =>
      ipcRenderer.invoke("application-authority:steps", input),
    approveApplicationAuthorityReviewed: (
      input: ApplicationAuthorityApproveInput,
    ) => ipcRenderer.invoke("application-authority:approve-reviewed", input),
    runApplicationAuthorityReviewed: (
      input: ApplicationAuthorityCommandInput,
    ) => ipcRenderer.invoke("application-authority:run-reviewed", input),
    revokeApplicationAuthorityReviewed: (
      input: ApplicationAuthorityCommandInput,
    ) => ipcRenderer.invoke("application-authority:revoke-reviewed", input),
    cancelApplicationAuthorityReview: (input: ApplicationAuthorityReview) =>
      ipcRenderer.invoke("application-authority:cancel-review", input),
    reviewAndExecuteEmployerStep: (input: EmployerNativeStepInput) =>
      ipcRenderer.invoke("employer:execute-step-reviewed", input),
    cancelEmployerStepReview: (requestId: string) =>
      ipcRenderer.invoke("employer:cancel-step-review", requestId),
    getEmployerHandoffState: (applicationId: string, profileId: string) =>
      ipcRenderer.invoke("employer:state", {
        application_id: applicationId,
        profile_id: profileId,
      }),
    reviewAndOpenEmployer: (input: EmployerOpenInput) =>
      ipcRenderer.invoke("employer:open-reviewed", input),
    reviewAndBindEmployer: (input: EmployerBindInput) =>
      ipcRenderer.invoke("employer:bind-reviewed", input),
    reviewAndRevokeEmployer: (input: EmployerRevokeInput) =>
      ipcRenderer.invoke("employer:revoke-reviewed", input),
    reviewAndSaveBoardJob: (input: BoardLocalSaveInput) =>
      ipcRenderer.invoke("discovery:board-save-reviewed", input),
    reviewAndSaveLinkedInJob: (input: LinkedInLocalSaveInput) =>
      ipcRenderer.invoke("discovery:linkedin-save-reviewed", input),
    reviewLinkedInJobPosting: (runId: string) =>
      ipcRenderer.invoke("portals:review-linkedin-job-posting", runId),
    navigateSupervisedPortalLink: (
      runId: string,
      controlKey: string,
      expectedPageFingerprint: string,
    ) =>
      ipcRenderer.invoke(
        "portals:navigate-reviewed-link",
        runId,
        controlKey,
        expectedPageFingerprint,
      ),
    submitSupervisedPortal: (
      runId: string,
      reviewFingerprint: string,
      greenhouseFormReviewFingerprint?: string | null,
    ) =>
      ipcRenderer.invoke(
        "portals:submit-supervised",
        runId,
        reviewFingerprint,
        greenhouseFormReviewFingerprint ?? null,
      ),
    stopSupervisedPortal: (runId: string) =>
      ipcRenderer.invoke("portals:stop-supervised", runId),
    listChallengeSessions: (workflowId?: string) =>
      ipcRenderer.invoke("challenges:list", workflowId),
    detectChallenge: (input: ChallengeSessionCreate) =>
      ipcRenderer.invoke("challenges:detect", input),
    getChallengeSuggestions: (sessionId: string) =>
      ipcRenderer.invoke("challenges:suggestions", sessionId),
    getChallengeModelRoutes: (sessionId: string) =>
      ipcRenderer.invoke("challenges:model-routes", sessionId),
    refreshChallenge: (sessionId: string) =>
      ipcRenderer.invoke("challenges:refresh", sessionId),
    answerChallenge: (sessionId: string, input: ChallengeAnswerCommand) =>
      ipcRenderer.invoke("challenges:answer", sessionId, input),
    completeChallenge: (sessionId: string, reviewFingerprint: string) =>
      ipcRenderer.invoke("challenges:complete", sessionId, reviewFingerprint),
    completeChallengeIntervention: (
      sessionId: string,
      priorFingerprint: string,
    ) =>
      ipcRenderer.invoke(
        "challenges:intervention-complete",
        sessionId,
        priorFingerprint,
      ),
    listIntegrationHealth: () =>
      ipcRenderer.invoke("communications:integrations"),
    getProviderConfigurationStatus: () =>
      ipcRenderer.invoke("communications:configuration"),
    selectAndImportProviderConfiguration: () =>
      ipcRenderer.invoke("communications:configuration-import"),
    clearProviderConfiguration: () =>
      ipcRenderer.invoke("communications:configuration-clear"),
    startProviderAuthorization: (provider: IntegrationProvider) =>
      ipcRenderer.invoke("communications:oauth-start", provider),
    revokeProviderAuthorization: (provider: IntegrationProvider) =>
      ipcRenderer.invoke("communications:oauth-revoke", provider),
    syncProviderMessages: (provider: IntegrationProvider) =>
      ipcRenderer.invoke("communications:messages-sync", provider),
    syncProviderCalendar: (provider: IntegrationProvider) =>
      ipcRenderer.invoke("communications:calendar-sync", provider),
    listSyncedCalendarEvents: () =>
      ipcRenderer.invoke("communications:calendar-events"),
    createCalendarPlan: (input: CalendarMutationCreate) =>
      ipcRenderer.invoke("communications:calendar-plan-create", input),
    reviewAndCreateCalendarEvent: (id: string, fingerprint: string) =>
      ipcRenderer.invoke(
        "communications:calendar-plan-review-create",
        id,
        fingerprint,
      ),
    listCommunicationRecords: () =>
      ipcRenderer.invoke("communications:records"),
    listCommunicationDrafts: () =>
      ipcRenderer.invoke("communications:drafts-list"),
    createCommunicationDraft: (input: CommunicationDraftCreate) =>
      ipcRenderer.invoke("communications:draft-create", input),
    sendCommunicationDraft: (id: string, fingerprint: string) =>
      ipcRenderer.invoke("communications:draft-send", id, fingerprint),
    listCommunicationAudits: () =>
      ipcRenderer.invoke("communications:audits-list"),
    getDailyCommunicationSummary: () =>
      ipcRenderer.invoke("communications:daily-summary"),
    getDesktopNotificationStatus: () =>
      ipcRenderer.invoke("notifications:status"),
    refreshDesktopNotifications: () =>
      ipcRenderer.invoke("notifications:refresh"),
    setNativeNotificationsEnabled: (enabled: boolean) =>
      ipcRenderer.invoke("notifications:set-native-enabled", enabled),
    getOperationsDashboard: () => ipcRenderer.invoke("operations:dashboard"),
    listMediaCleanup: () => ipcRenderer.invoke("ai:media-cleanup-list"),
    retryMediaCleanup: () => ipcRenderer.invoke("ai:media-cleanup-retry"),
    resolveMediaCleanup: (
      id: string,
      expectedUpdatedAt: string,
      confirmation: string,
    ) =>
      ipcRenderer.invoke(
        "ai:media-cleanup-resolve",
        id,
        expectedUpdatedAt,
        confirmation,
      ),
    listBackups: () => ipcRenderer.invoke("operations:backups"),
    listBackupSchedules: () =>
      ipcRenderer.invoke("operations:backup-schedules"),
    createBackup: (label: string) =>
      ipcRenderer.invoke("operations:create-backup", label),
    createBackupSchedule: (label: string, intervalHours: number) =>
      ipcRenderer.invoke(
        "operations:create-backup-schedule",
        label,
        intervalHours,
      ),
    verifyBackup: (backupId: string) =>
      ipcRenderer.invoke("operations:verify-backup", backupId),
    stageRestore: (backupId: string) =>
      ipcRenderer.invoke("operations:stage-restore", backupId),
    applyRestore: (planId: string, fingerprint: string) =>
      ipcRenderer.invoke("operations:apply-restore", planId, fingerprint),
    listHelpTopics: () => ipcRenderer.invoke("operations:help"),
    exportSupportDiagnostics: () =>
      ipcRenderer.invoke("operations:export-diagnostics"),
    getUpdateStatus: () => ipcRenderer.invoke("updates:status"),
    checkForUpdates: () => ipcRenderer.invoke("updates:check"),
    downloadUpdate: () => ipcRenderer.invoke("updates:download"),
    installUpdate: () => ipcRenderer.invoke("updates:install"),
    onUpdateStatus: (listener: (status: DesktopUpdateStatus) => void) => {
      const handler = (
        _event: Electron.IpcRendererEvent,
        status: DesktopUpdateStatus,
      ) => listener(status);
      ipcRenderer.on("updates:status", handler);
      return () => ipcRenderer.removeListener("updates:status", handler);
    },
    onDesktopNotificationStatus: (
      listener: (status: DesktopNotificationStatus) => void,
    ) => {
      const handler = (
        _event: Electron.IpcRendererEvent,
        status: DesktopNotificationStatus,
      ) => listener(status);
      ipcRenderer.on("notifications:status", handler);
      return () => ipcRenderer.removeListener("notifications:status", handler);
    },
    onDesktopNotificationActivated: (
      listener: (destination: DesktopNotificationDestination) => void,
    ) => {
      const handler = (
        _event: Electron.IpcRendererEvent,
        destination: DesktopNotificationDestination,
      ) => listener(destination);
      ipcRenderer.on("notifications:activated", handler);
      return () =>
        ipcRenderer.removeListener("notifications:activated", handler);
    },
    onStatus: (listener: (status: BackendRuntimeStatus) => void) => {
      const handler = (
        _event: Electron.IpcRendererEvent,
        status: BackendRuntimeStatus,
      ) => listener(status);
      ipcRenderer.on("workbench:status", handler);
      return () => ipcRenderer.removeListener("workbench:status", handler);
    },
  },
});
