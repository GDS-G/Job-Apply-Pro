import "@testing-library/jest-dom/vitest";

import type { DesktopBridge } from "@job-apply-pro/contracts";

const bridge: DesktopBridge = {
  platform: "win32",
  versions: { electron: "test", chrome: "test", node: "test" },
  workbench: {
    listRecurringPreparations: async () => [],
    prepareRecurringListing: async () => {
      throw new Error("Not configured");
    },
    listRecurringSearches: async () => [],
    reviewRecurringSearch: async () => null,
    controlRecurringSearch: async () => null,
    listRecurringSearchOccurrences: async () => [],
    cancelRecurringSearchReview: async () => undefined,

    reviewAndOpenProviderSetup: async () => null,
    listProviderSetupSessions: async () => [],
    closeProviderSetup: async () => {
      throw new Error("No provider setup fixture");
    },
    cancelProviderSetupReview: async () => undefined,
    listSearchExecutions: async () => [],
    reviewAndOpenSearch: async () => null,
    reviewAndCaptureSearch: async () => null,
    closeSearchExecution: async () => {
      throw new Error("No search execution fixture");
    },
    cancelSearchExecutionReview: async () => undefined,

    getRuntimeCapabilities: async () => ({
      active: {
        browser_enabled: false,
        field_execution_enabled: false,
        submission_review_enabled: false,
        providers: [],
      },
      saved: {
        schema_version: 1,
        revision: 0,
        capabilities: {
          browser_enabled: false,
          field_execution_enabled: false,
          submission_review_enabled: false,
          providers: [],
        },
      },
      restart_required: false,
    }),
    saveRuntimeCapabilitiesReviewed: async () => null,
    cancelRuntimeCapabilityReview: async () => {},
    reviewCapturedSearch: async () => {
      throw new Error("No captured search fixture");
    },
    getSearchConfiguration: async () => ({
      bindings: [],
      policies: [],
      execution_available: false,
    }),
    saveAccountBinding: async () => null,
    saveSearchPolicy: async () => null,
    cancelSearchConfigurationReview: async () => undefined,
    listApplicationAuthorities: async () => [],
    listApplicationAuthoritySteps: async () => [],
    approveApplicationAuthorityReviewed: async () => null,
    runApplicationAuthorityReviewed: async () => null,
    revokeApplicationAuthorityReviewed: async () => null,
    cancelApplicationAuthorityReview: async () => {},
    reviewAndExecuteEmployerStep: async () => null,
    cancelEmployerStepReview: async () => {},
    getEmployerHandoffState: async (applicationId) => ({
      application_id: applicationId,
      admissions: [],
      bindings: [],
      read_only: true,
    }),
    reviewAndOpenEmployer: async () => null,
    reviewAndBindEmployer: async () => null,
    reviewAndRevokeEmployer: async () => null,
    getRecurringConfiguration: async () => ({
      execution_available: false,
      execution_mode: "OFFLINE_ONLY",
      schedules: [],
      budget: null,
      summaries: [],
    }),
    saveRecurringSchedule: async (_profileId, command) => ({
      policy: command.policy,
      revision: command.expected_revision + 1,
    }),
    saveRecurringBudget: async (profileId, command) => ({
      profile_id: profileId,
      revision: command.expected_revision + 1,
      max_dispatches_per_utc_day: command.max_dispatches_per_utc_day,
    }),
    getStatus: async () => ({
      state: "ready",
      message: "Encrypted local backend connected.",
      checked_at: new Date(0).toISOString(),
    }),
    listWorkflows: async () => [],
    getJobReadiness: async () => {
      throw new Error("Not implemented in this test.");
    },
    previewJobRequirements: async () => {
      throw new Error("Not implemented in this test.");
    },
    approveJobRequirements: async () => null,
    previewJobQualification: async () => {
      throw new Error("Not implemented in this test.");
    },
    approveJobQualification: async () => null,
    previewJobResume: async () => {
      throw new Error("Not implemented in this test.");
    },
    approveJobResume: async () => null,
    previewFinalSubmissionReviewed: async () => {
      throw new Error("Not implemented in this test.");
    },
    submitFinalApplicationReviewed: async () => null,
    listFinalSubmissions: async () => [],
    reconcileFinalSubmission: async () => {
      throw new Error("Not implemented in this test.");
    },
    cancelFinalSubmissionReview: async () => null,
    listScheduledApplications: async () => [],
    approveScheduledApplication: async () => null,
    revokeScheduledApplication: async () => null,
    cancelScheduledApplicationReview: async () => {},
    reviewSavedBoardLaunch: async () => null,
    cancelSavedBoardLaunchReview: async () => {},
    previewGreenhouseApplicationLaunch: async () => {
      throw new Error("Not implemented in this test.");
    },
    startGreenhouseApplicationLaunch: async () => null,
    executeGreenhouseFormAction: async () => null,
    listGreenhouseJobs: async () => {
      throw new Error("Not implemented in this test.");
    },
    reviewGreenhouseJob: async () => {
      throw new Error("Not implemented in this test.");
    },
    importGreenhouseJob: async () => {
      throw new Error("Not implemented in this test.");
    },
    listBrowserSessions: async () => [],
    listBrowserProfiles: async () => [],
    retireBrowserProfile: async () => null,
    cleanupBrowserProfile: async () => null,
    reconcileBrowserField: async () => {
      throw new Error("Not implemented in this test.");
    },
    reconcileBrowserNavigation: async () => {
      throw new Error("Not implemented in this test.");
    },
    reconcileBrowserUpload: async () => {
      throw new Error("Not implemented in this test.");
    },
    reconcileBrowserSubmission: async () => {
      throw new Error("Not implemented in this test.");
    },
    getCandidateKnowledge: async (profileId) => ({
      profile_id: profileId,
      documents: [],
      claims: [],
      answers: [],
    }),
    selectAndImportResume: async () => null,
    previewDocumentSelection: async () => {
      throw new Error("Not implemented in this test.");
    },
    approveDocumentSelection: async () => null,
    reviewCandidateClaim: async () => {
      throw new Error("Not implemented in this test.");
    },
    createAnswer: async () => null,
    updateAnswer: async () => null,
    listAnswerRevisions: async () => [],
    draftApplicationAnswer: async () => {
      throw new Error("Not implemented in this test.");
    },
    listApplicationAnswers: async () => [],
    reviewApplicationAnswer: async () => null,
    promoteApplicationAnswer: async () => null,
    previewApplicationFieldBinding: async () => {
      throw new Error("Not implemented in this test.");
    },
    approveApplicationFieldBinding: async () => null,
    listApplicationFieldBindings: async () => [],
    executeApplicationField: async () => null,
    listApplicationFieldExecutions: async () => [],
    reviewApplicationFieldCoverage: async (runId, applicationId) => ({
      application_id: applicationId,
      supervised_run_id: runId,
      portal: "REFERENCE_ATS",
      page_fingerprint: "fixture-page",
      required_control_count: 0,
      satisfied_on_page_count: 0,
      ready_to_execute_count: 0,
      already_verified_count: 0,
      manual_required_count: 0,
      unbound_count: 0,
      stale_binding_count: 0,
      ambiguous_binding_count: 0,
      items: [],
      review_fingerprint: "0".repeat(64),
    }),
    previewTailoredDocument: async () => {
      throw new Error("Not implemented in this test.");
    },
    generateTailoredDocument: async () => null,
    listCandidates: async () => [],
    createCandidate: async () => {
      throw new Error("Not implemented in this test.");
    },
    startMockWorkflow: async () => {
      throw new Error("Not implemented in this test.");
    },
    controlWorkflow: async () => {
      throw new Error("Not implemented in this test.");
    },
    listPortalRuns: async () => [],
    listPortalCatalog: async () => [],
    prepareReferencePortal: async () => {
      throw new Error("Not implemented in this test.");
    },
    confirmReferencePortal: async () => {
      throw new Error("Not implemented in this test.");
    },
    previewApplicationRoute: async () => {
      throw new Error("Not implemented in this test.");
    },
    previewFullApplication: async () => {
      throw new Error("Not implemented in this test.");
    },
    reviewBoardAssessment: async () => {
      throw new Error("Not implemented in this test.");
    },
    getScheduledStepPolling: async () => ({
      enabled: false,
      revision: 1,
      available: false,
      requires_open_app: true,
      final_submission_supported: false,
      active_step_count: 0,
      last_error: null,
    }),
    setScheduledStepPolling: async () => null,
    listScheduledStepGrants: async () => [],
    listScheduledStepReports: async () => [],
    revokeScheduledStepGrant: async () => null,
    runScheduledStepDue: async () => null,
    listSupervisedPortalRuns: async () => [],
    startSupervisedPortal: async () => {
      throw new Error("Not implemented in this test.");
    },
    captureSupervisedPortal: async () => {
      throw new Error("Not implemented in this test.");
    },
    reviewLinkedInJobIdentity: async () => {
      throw new Error("Not implemented in this test.");
    },
    reviewAndSaveBoardJob: async () => null,
    reviewAndSaveLinkedInJob: async () => null,
    reviewLinkedInJobPosting: async () => {
      throw new Error("Not implemented in this test.");
    },
    navigateSupervisedPortalLink: async () => null,
    submitSupervisedPortal: async () => null,
    stopSupervisedPortal: async () => {
      throw new Error("Not implemented in this test.");
    },
    listChallengeSessions: async () => [],
    detectChallenge: async () => {
      throw new Error("Not implemented in this test.");
    },
    getChallengeSuggestions: async () => [],
    getChallengeModelRoutes: async () => [],
    refreshChallenge: async () => {
      throw new Error("Not implemented in this test.");
    },
    answerChallenge: async () => {
      throw new Error("Not implemented in this test.");
    },
    completeChallenge: async () => {
      throw new Error("Not implemented in this test.");
    },
    completeChallengeIntervention: async () => {
      throw new Error("Not implemented in this test.");
    },
    listIntegrationHealth: async () => [
      {
        provider: "GMAIL",
        status: "NOT_CONFIGURED",
        message: "OAuth is not configured",
        read_enabled: false,
        write_enabled: false,
        granted_scopes: [],
      },
    ],
    getProviderConfigurationStatus: async () => ({
      source: "NOT_CONFIGURED",
      providers: [],
      automatic_categories: [],
      updated_at: null,
    }),
    selectAndImportProviderConfiguration: async () => null,
    clearProviderConfiguration: async () => null,
    startProviderAuthorization: async () => {
      throw new Error("OAuth client is not configured in this test.");
    },
    revokeProviderAuthorization: async (provider) => ({
      provider,
      status: "AUTHORIZATION_REQUIRED",
      granted_scopes: [],
    }),
    syncProviderMessages: async (provider) => ({
      provider,
      fetched_count: 0,
      imported_count: 0,
      duplicate_count: 0,
      record_ids: [],
      sync_mode: "INITIAL",
      cursor_updated_at: new Date(0).toISOString(),
    }),
    syncProviderCalendar: async (provider) => ({
      provider,
      fetched_count: 0,
      stored_count: 0,
      removed_count: 0,
      window_start: new Date(0).toISOString(),
      window_end: new Date(0).toISOString(),
      synced_at: new Date(0).toISOString(),
    }),
    listSyncedCalendarEvents: async () => [],
    createCalendarPlan: async () => {
      throw new Error("Not implemented in this test.");
    },
    reviewAndCreateCalendarEvent: async () => null,
    listCommunicationRecords: async () => [],
    listCommunicationDrafts: async () => [],
    listCommunicationAudits: async () => [],
    createCommunicationDraft: async () => {
      throw new Error("Not implemented in this test.");
    },
    sendCommunicationDraft: async () => null,
    getDailyCommunicationSummary: async () => ({
      generated_at: new Date(0).toISOString(),
      analyzed_messages: 0,
      review_required: 0,
      scheduled_follow_ups: 0,
      due_follow_ups: 0,
      planned_mutations: 0,
      confirmed_mutations: 0,
    }),
    getDesktopNotificationStatus: async () => ({
      native_enabled: false,
      native_supported: true,
      poll_interval_seconds: 60,
      active_notifications: [],
      delivered_count: 0,
      last_checked_at: new Date(0).toISOString(),
      last_error: null,
    }),
    refreshDesktopNotifications: async () => ({
      native_enabled: false,
      native_supported: true,
      poll_interval_seconds: 60,
      active_notifications: [],
      delivered_count: 0,
      last_checked_at: new Date(0).toISOString(),
      last_error: null,
    }),
    setNativeNotificationsEnabled: async (enabled) => ({
      native_enabled: enabled,
      native_supported: true,
      poll_interval_seconds: 60,
      active_notifications: [],
      delivered_count: 0,
      last_checked_at: new Date(0).toISOString(),
      last_error: null,
    }),
    getOperationsDashboard: async () => ({
      generated_at: new Date(0).toISOString(),
      applications: {
        jobs_discovered: 0,
        applications_total: 0,
        submission_attempted: 0,
        submission_confirmed: 0,
        tracking_active: 0,
        failed: 0,
        duplicated: 0,
        interviews_received: 0,
        offers_received: 0,
        recruiter_messages: 0,
      },
      models: {
        invocations: 0,
        successful: 0,
        failed: 0,
        input_tokens: 0,
        output_tokens: 0,
        cost_micros: 0,
        average_latency_ms: 0,
        by_provider: {},
      },
      portals: [],
      application_report: [],
      interview_report: [],
      external_effects: {
        total: 1,
        unresolved: 1,
        by_status: { UNCERTAIN: 1 },
        by_kind: { AI_COMPLETION: 1 },
      },
      unresolved_external_effects: [
        {
          id: "00000000-0000-4000-8000-000000000063",
          kind: "AI_COMPLETION",
          subject_type: "model_request",
          subject_id: "fixture-request",
          status: "UNCERTAIN",
          error_code: "PROVIDER_RESPONSE_UNAVAILABLE",
          attempt_count: 1,
          created_at: new Date(0).toISOString(),
          updated_at: new Date(0).toISOString(),
          completed_at: new Date(0).toISOString(),
          reconciliation_available: false,
        },
      ],
      backup_count: 0,
      latest_backup: null,
      license: {
        status: "DEVELOPMENT",
        message: "Development entitlement",
        recovery_allowed: true,
        payment_enabled: false,
      },
    }),
    listBackups: async () => [],
    listMediaCleanup: async () => ({ items: [] }),
    retryMediaCleanup: async () => ({ items: [] }),
    resolveMediaCleanup: async () => ({ items: [] }),
    listBackupSchedules: async () => [],
    createBackup: async () => {
      throw new Error("Not implemented in this test.");
    },
    createBackupSchedule: async () => {
      throw new Error("Not implemented in this test.");
    },
    verifyBackup: async () => ({
      backup_id: "backup-test",
      valid: true,
      reasons: [],
      verified_entries: 0,
      verified_at: new Date(0).toISOString(),
    }),
    stageRestore: async () => {
      throw new Error("Not implemented in this test.");
    },
    applyRestore: async () => false,
    listHelpTopics: async () => [],
    exportSupportDiagnostics: async () => null,
    getUpdateStatus: async () => ({
      state: "DISABLED",
      current_version: "0.30.0-alpha.1",
      message: "Updates are disabled for development builds.",
      checked_at: new Date(0).toISOString(),
    }),
    checkForUpdates: async () => ({
      state: "DISABLED",
      current_version: "0.30.0-alpha.1",
      message: "Updates are disabled for development builds.",
      checked_at: new Date(0).toISOString(),
    }),
    downloadUpdate: async () => ({
      state: "DISABLED",
      current_version: "0.30.0-alpha.1",
      message: "Updates are disabled for development builds.",
      checked_at: new Date(0).toISOString(),
    }),
    installUpdate: async () => undefined,
    onUpdateStatus: (listener) => {
      listener({
        state: "DISABLED",
        current_version: "0.30.0-alpha.1",
        message: "Updates are disabled for development builds.",
        checked_at: new Date(0).toISOString(),
      });
      return () => undefined;
    },
    onDesktopNotificationStatus: () => () => undefined,
    onDesktopNotificationActivated: () => () => undefined,
    onStatus: () => () => undefined,
  },
};

Object.defineProperty(window, "jobApplyPro", {
  value: bridge,
  configurable: true,
});
