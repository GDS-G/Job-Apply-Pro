import { SearchConfigurationPanel } from "./SearchConfigurationPanel";
import { ScheduledStepPanel } from "./ScheduledStepPanel";
import { RecurringConfigurationPanel } from "./RecurringConfigurationPanel";
import { RuntimeCapabilityPanel } from "./RuntimeCapabilityPanel";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Bell,
  Bot,
  BriefcaseBusiness,
  CalendarDays,
  Check,
  CircleStop,
  FileText,
  Gauge,
  LayoutDashboard,
  ListChecks,
  Mail,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Upload,
  UserRound,
  X,
} from "lucide-react";

import type {
  ApplicationAnswer,
  ApplicationAnswerDraftInput,
  ApplicationAnswerReviewInput,
  ApplicationFieldBinding,
  ApplicationFieldExecution,
  ApplicationFieldCoverageReview,
  ApplicationFieldBindingPreview,
  ApplicationFieldBindingPreviewInput,
  AnswerLibraryInput,
  AnswerLibraryRevision,
  BackendRuntimeStatus,
  BackupManifest,
  BackupSchedule,
  BrowserProfileSnapshot,
  BrowserSessionSnapshot,
  CandidateDocumentImportInput,
  CandidateKnowledgeSnapshot,
  CandidateProfile,
  CandidateSummary,
  ChallengeAnswerSuggestion,
  ChallengeSessionSnapshot,
  CommunicationRecord,
  DailyCommunicationSummary,
  DesktopUpdateStatus,
  DesktopNotificationDestination,
  DesktopNotificationStatus,
  DocumentSelectionPreview,
  DocumentSelectionRequest,
  HelpTopic,
  IntegrationHealth,
  IntegrationProvider,
  LinkedInJobIdentityReview,
  LinkedInJobPostingReview,
  OperationsDashboard,
  ProviderConfigurationStatus,
  PortalAdapterDefinition,
  PortalKind,
  PortalRunSnapshot,
  RestorePlan,
  SupervisedPortalRunSnapshot,
  TailoredDocumentPreview,
  TailoredDocumentRequest,
  WorkflowControlAction,
  WorkflowRunSnapshot,
} from "@job-apply-pro/contracts";

import { MediaCleanupPanel } from "./MediaCleanupPanel";
import { MailDraftPanel } from "./MailDraftPanel";
import {
  CalendarEventPanel,
  eligibleCalendarWriteProviders,
} from "./CalendarEventPanel";
import { GreenhouseDiscoveryPanel } from "./GreenhouseDiscoveryPanel";
import { JobReadinessPanel } from "./JobReadinessPanel";
import { ApplicationPlanningPanel } from "./ApplicationPlanningPanel";
import { LinkedInSavePanel } from "./LinkedInSavePanel";
import { ApplicationWorkspaceGuide } from "./ApplicationWorkspaceGuide";

const initialStatus: BackendRuntimeStatus = {
  state: "starting",
  message: "Connecting to the encrypted local backend…",
  checked_at: new Date(0).toISOString(),
};

const stateLabels: Record<string, string> = {
  DISCOVERED: "Discovered",
  DEDUPLICATED: "Identity checked",
  SCORED: "Fit scored",
  ELIGIBILITY_CHECKED: "Eligibility checked",
  DOCUMENTS_SELECTED: "Documents selected",
  APPLICATION_OPENED: "Application opened",
  FORM_MAPPED: "Form mapped",
  ANSWERS_VALIDATED: "Answers validated",
  READY_TO_SUBMIT: "Ready for review",
  SUBMISSION_ATTEMPTED: "Submission attempted",
  SUBMISSION_CONFIRMED: "Submission confirmed",
  TRACKING_ACTIVE: "Tracking active",
  USER_TAKEOVER: "Paused for takeover",
  FAILED_RETRYABLE: "Retry available",
  FAILED_TERMINAL: "Stopped",
  CLOSED: "Closed",
};

function readableError(error: unknown): string {
  return error instanceof Error
    ? error.message
    : "The local operation failed unexpectedly.";
}

function AppMark() {
  return (
    <div className="app-mark" aria-label="Job Apply Pro">
      <div className="app-mark__symbol">
        <Sparkles size={19} strokeWidth={2.25} />
      </div>
      <div>
        <strong>Job Apply Pro</strong>
        <span>Guided workspace</span>
      </div>
    </div>
  );
}

export function App() {
  const [status, setStatus] = useState(initialStatus);
  const [activeNavigation, setActiveNavigation] =
    useState("workbench-overview");
  const [workflows, setWorkflows] = useState<WorkflowRunSnapshot[]>([]);
  const [browserSessions, setBrowserSessions] = useState<
    BrowserSessionSnapshot[]
  >([]);
  const [browserProfiles, setBrowserProfiles] = useState<
    BrowserProfileSnapshot[]
  >([]);
  const [portalRuns, setPortalRuns] = useState<PortalRunSnapshot[]>([]);
  const [supervisedPortalRuns, setSupervisedPortalRuns] = useState<
    SupervisedPortalRunSnapshot[]
  >([]);
  const [linkedInJobIdentity, setLinkedInJobIdentity] =
    useState<LinkedInJobIdentityReview | null>(null);
  const [linkedInJobPosting, setLinkedInJobPosting] =
    useState<LinkedInJobPostingReview | null>(null);
  const [portalCatalog, setPortalCatalog] = useState<PortalAdapterDefinition[]>(
    [],
  );
  const [challengeSessions, setChallengeSessions] = useState<
    ChallengeSessionSnapshot[]
  >([]);
  const [challengeSuggestions, setChallengeSuggestions] = useState<
    ChallengeAnswerSuggestion[]
  >([]);
  const [integrationHealth, setIntegrationHealth] = useState<
    IntegrationHealth[]
  >([]);
  const [providerConfiguration, setProviderConfiguration] =
    useState<ProviderConfigurationStatus | null>(null);
  const [communications, setCommunications] = useState<CommunicationRecord[]>(
    [],
  );
  const [communicationSummary, setCommunicationSummary] =
    useState<DailyCommunicationSummary | null>(null);
  const [operations, setOperations] = useState<OperationsDashboard | null>(
    null,
  );
  const [backups, setBackups] = useState<BackupManifest[]>([]);
  const [backupSchedules, setBackupSchedules] = useState<BackupSchedule[]>([]);
  const [restorePlan, setRestorePlan] = useState<RestorePlan | null>(null);
  const [helpTopics, setHelpTopics] = useState<HelpTopic[]>([]);
  const [updateStatus, setUpdateStatus] = useState<DesktopUpdateStatus | null>(
    null,
  );
  const [notificationStatus, setNotificationStatus] =
    useState<DesktopNotificationStatus | null>(null);
  const [diagnosticPath, setDiagnosticPath] = useState<string | null>(null);
  // undefined restores the initial workflow; null is a deliberate profile-only workspace.
  const [selectedId, setSelectedId] = useState<string | null | undefined>(
    undefined,
  );
  const [profile, setProfile] = useState<CandidateProfile | null>(null);
  const [profileId, setProfileId] = useState<string | null>(null);
  const [candidateSummaries, setCandidateSummaries] = useState<
    CandidateSummary[]
  >([]);
  const [showProfileForm, setShowProfileForm] = useState(false);
  const [stepCaptureRequired, setStepCaptureRequired] = useState<string[]>([]);
  const stepInFlight = useRef(false);
  const stepScope = useRef({ key: "", revision: 0 });
  const activeProfileId = useRef<string | null>(null);
  const refreshContextEpoch = useRef(0);
  const refreshRequestSequence = useRef(0);
  const appliedRefreshSequence = useRef(0);
  const [knowledge, setKnowledge] = useState<CandidateKnowledgeSnapshot | null>(
    null,
  );
  const [answerHistory, setAnswerHistory] = useState<
    Record<string, AnswerLibraryRevision[]>
  >({});
  const [applicationAnswers, setApplicationAnswers] = useState<
    ApplicationAnswer[]
  >([]);
  const [answerApplicationId, setAnswerApplicationId] = useState<string | null>(
    null,
  );
  const [fieldBindings, setFieldBindings] = useState<ApplicationFieldBinding[]>(
    [],
  );
  const [fieldExecutions, setFieldExecutions] = useState<
    ApplicationFieldExecution[]
  >([]);
  const [fieldCoverage, setFieldCoverage] =
    useState<ApplicationFieldCoverageReview | null>(null);
  const [fieldBindingPreview, setFieldBindingPreview] = useState<{
    input: ApplicationFieldBindingPreviewInput;
    preview: ApplicationFieldBindingPreview;
  } | null>(null);
  const [detectedControlKey, setDetectedControlKey] = useState("");
  const [tailoredDocument, setTailoredDocument] = useState<{
    input: TailoredDocumentRequest;
    preview: TailoredDocumentPreview;
  } | null>(null);
  const [documentSelection, setDocumentSelection] = useState<{
    input: DocumentSelectionRequest;
    preview: DocumentSelectionPreview;
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refreshError, setRefreshError] = useState<string | null>(null);
  const [ingestionWarnings, setIngestionWarnings] = useState<string[]>([]);
  const [providerSyncMessage, setProviderSyncMessage] = useState<string | null>(
    null,
  );
  const [reconciliationMessage, setReconciliationMessage] = useState<
    string | null
  >(null);
  const [profileLifecycleMessage, setProfileLifecycleMessage] = useState<
    string | null
  >(null);

  const selected =
    workflows.find((workflow) => workflow.workflow_id === selectedId) ?? null;
  const availableProfiles = useMemo(() => {
    const summaries = new Map(
      candidateSummaries.map((item) => [item.id, item]),
    );
    for (const workflow of workflows) {
      if (!summaries.has(workflow.profile_id)) {
        summaries.set(workflow.profile_id, {
          id: workflow.profile_id,
          display_name: workflow.candidate_display_name,
        });
      }
    }
    if (profile && !summaries.has(profile.id)) {
      summaries.set(profile.id, {
        id: profile.id,
        display_name: profile.display_name,
      });
    }
    return [...summaries.values()];
  }, [candidateSummaries, profile, workflows]);
  const calendarWriteProviders = useMemo(
    () =>
      eligibleCalendarWriteProviders(integrationHealth, providerConfiguration),
    [integrationHealth, providerConfiguration],
  );

  const refreshWorkflows = useCallback(async () => {
    const epoch = refreshContextEpoch.current;
    const sequence = ++refreshRequestSequence.current;
    try {
      const [
        items,
        candidates,
        sessions,
        profiles,
        runs,
        supervisedRuns,
        challenges,
        adapters,
        integrations,
        configuration,
        records,
        summary,
        operationsSnapshot,
        backupItems,
        scheduleItems,
        topics,
        desktopUpdate,
        desktopNotifications,
      ] = await Promise.all([
        window.jobApplyPro.workbench.listWorkflows(),
        window.jobApplyPro.workbench.listCandidates(),
        window.jobApplyPro.workbench.listBrowserSessions(),
        window.jobApplyPro.workbench.listBrowserProfiles(),
        window.jobApplyPro.workbench.listPortalRuns(),
        window.jobApplyPro.workbench.listSupervisedPortalRuns(),
        window.jobApplyPro.workbench.listChallengeSessions(),
        window.jobApplyPro.workbench.listPortalCatalog(),
        window.jobApplyPro.workbench.listIntegrationHealth(),
        window.jobApplyPro.workbench.getProviderConfigurationStatus(),
        window.jobApplyPro.workbench.listCommunicationRecords(),
        window.jobApplyPro.workbench.getDailyCommunicationSummary(),
        window.jobApplyPro.workbench.getOperationsDashboard(),
        window.jobApplyPro.workbench.listBackups(),
        window.jobApplyPro.workbench.listBackupSchedules(),
        window.jobApplyPro.workbench.listHelpTopics(),
        window.jobApplyPro.workbench.getUpdateStatus(),
        window.jobApplyPro.workbench.getDesktopNotificationStatus(),
      ]);
      if (
        epoch !== refreshContextEpoch.current ||
        sequence <= appliedRefreshSequence.current
      ) {
        return;
      }
      appliedRefreshSequence.current = sequence;
      setWorkflows(items);
      setCandidateSummaries(candidates);
      setBrowserSessions(sessions);
      setBrowserProfiles(profiles);
      setPortalRuns(runs);
      setSupervisedPortalRuns(supervisedRuns);
      setChallengeSessions(challenges);
      setPortalCatalog(adapters);
      setIntegrationHealth(integrations);
      setProviderConfiguration(configuration);
      setCommunications(records);
      setCommunicationSummary(summary);
      setOperations(operationsSnapshot);
      setBackups(backupItems);
      setBackupSchedules(scheduleItems);
      setHelpTopics(topics);
      setUpdateStatus(desktopUpdate);
      setNotificationStatus(desktopNotifications);
      const first = items[0];
      setSelectedId((current) =>
        current === undefined ? (first?.workflow_id ?? null) : current,
      );
      setProfileId(
        (current) => current ?? first?.profile_id ?? candidates[0]?.id ?? null,
      );
      setRefreshError(null);
    } catch (caught) {
      if (
        epoch === refreshContextEpoch.current &&
        sequence > appliedRefreshSequence.current
      ) {
        appliedRefreshSequence.current = sequence;
        setRefreshError(readableError(caught));
      }
    }
  }, []);

  const retirePortalProfile = useCallback(
    async (engine: BrowserProfileSnapshot["engine"], profileName: string) => {
      setBusy(true);
      setError(null);
      setProfileLifecycleMessage(null);
      try {
        const result = await window.jobApplyPro.workbench.retireBrowserProfile(
          engine,
          profileName,
        );
        if (result) {
          await refreshWorkflows();
          setProfileLifecycleMessage(result.notice);
        }
      } catch (caught) {
        setError(readableError(caught));
      } finally {
        setBusy(false);
      }
    },
    [refreshWorkflows],
  );

  const cleanupPortalProfile = useCallback(
    async (
      engine: BrowserProfileSnapshot["engine"],
      profileName: string,
      cleanupId: string,
    ) => {
      setBusy(true);
      setError(null);
      setProfileLifecycleMessage(null);
      try {
        const result = await window.jobApplyPro.workbench.cleanupBrowserProfile(
          engine,
          profileName,
          cleanupId,
        );
        if (result) {
          await refreshWorkflows();
          setProfileLifecycleMessage(result.notice);
        }
      } catch (caught) {
        setError(readableError(caught));
      } finally {
        setBusy(false);
      }
    },
    [refreshWorkflows],
  );

  const startProviderAuthorization = useCallback(
    async (provider: IntegrationProvider) => {
      setBusy(true);
      try {
        await window.jobApplyPro.workbench.startProviderAuthorization(provider);
        setError(null);
      } catch (caught) {
        setError(readableError(caught));
      } finally {
        setBusy(false);
      }
    },
    [],
  );

  const importProviderConfiguration = useCallback(async () => {
    setBusy(true);
    try {
      const result =
        await window.jobApplyPro.workbench.selectAndImportProviderConfiguration();
      if (result) {
        await refreshWorkflows();
        setProviderSyncMessage(
          `Encrypted provider configuration imported for ${result.providers.length} provider${result.providers.length === 1 ? "" : "s"}. Account authorization is still required.`,
        );
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }, [refreshWorkflows]);

  const clearProviderConfiguration = useCallback(async () => {
    setBusy(true);
    try {
      const result =
        await window.jobApplyPro.workbench.clearProviderConfiguration();
      if (result) {
        await refreshWorkflows();
        setProviderSyncMessage(
          "Local provider configuration cleared. Provider consent was not revoked.",
        );
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }, [refreshWorkflows]);

  const revokeProviderAuthorization = useCallback(
    async (provider: IntegrationProvider) => {
      setBusy(true);
      try {
        await window.jobApplyPro.workbench.revokeProviderAuthorization(
          provider,
        );
        await refreshWorkflows();
      } catch (caught) {
        setError(readableError(caught));
      } finally {
        setBusy(false);
      }
    },
    [refreshWorkflows],
  );

  const syncProviderMessages = useCallback(
    async (provider: IntegrationProvider) => {
      setBusy(true);
      try {
        const result =
          await window.jobApplyPro.workbench.syncProviderMessages(provider);
        await refreshWorkflows();
        setProviderSyncMessage(
          `${provider.replaceAll("_", " ")}: ${result.sync_mode.toLocaleLowerCase()} sync fetched ${result.fetched_count}, imported ${result.imported_count}, already present ${result.duplicate_count}.`,
        );
      } catch (caught) {
        setError(readableError(caught));
      } finally {
        setBusy(false);
      }
    },
    [refreshWorkflows],
  );

  const syncProviderCalendar = useCallback(
    async (provider: IntegrationProvider) => {
      setBusy(true);
      try {
        const result =
          await window.jobApplyPro.workbench.syncProviderCalendar(provider);
        await refreshWorkflows();
        await window.jobApplyPro.workbench.refreshDesktopNotifications();
        setProviderSyncMessage(
          `${provider.replaceAll("_", " ")}: fetched ${result.fetched_count}, stored ${result.stored_count}, removed ${result.removed_count} stale events through ${new Date(result.window_end).toLocaleDateString()}.`,
        );
      } catch (caught) {
        setError(readableError(caught));
      } finally {
        setBusy(false);
      }
    },
    [refreshWorkflows],
  );

  const refreshKnowledge = useCallback(async (targetProfileId: string) => {
    try {
      const snapshot =
        await window.jobApplyPro.workbench.getCandidateKnowledge(
          targetProfileId,
        );
      if (activeProfileId.current === targetProfileId) setKnowledge(snapshot);
    } catch (caught) {
      if (activeProfileId.current === targetProfileId) {
        setError(readableError(caught));
      }
    }
  }, []);

  const navigateWorkspace = useCallback((sectionId: string) => {
    const section = document.getElementById(sectionId);
    if (!section) return;
    section.focus({ preventScroll: true });
    section.scrollIntoView?.({ behavior: "smooth", block: "start" });
    setActiveNavigation(sectionId);
  }, []);
  const navigationClass = (sectionId: string) =>
    `nav-item${activeNavigation === sectionId ? " nav-item--active" : ""}`;

  const focusNotificationDestination = useCallback(
    (destination: DesktopNotificationDestination) => {
      const targets: Record<DesktopNotificationDestination, string> = {
        WORKFLOWS: "workflow-queue",
        CHALLENGES: "challenge-framework",
        COMMUNICATIONS: "communication-scheduling",
        OPERATIONS: "operations-recovery",
      };
      document.getElementById(targets[destination])?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    },
    [],
  );

  const setNativeNotificationsEnabled = useCallback(
    async (enabled: boolean) => {
      setBusy(true);
      try {
        setNotificationStatus(
          await window.jobApplyPro.workbench.setNativeNotificationsEnabled(
            enabled,
          ),
        );
        setError(null);
      } catch (caught) {
        setError(readableError(caught));
      } finally {
        setBusy(false);
      }
    },
    [],
  );

  const refreshDesktopNotifications = useCallback(async () => {
    try {
      setNotificationStatus(
        await window.jobApplyPro.workbench.refreshDesktopNotifications(),
      );
      setError(null);
    } catch (caught) {
      setError(readableError(caught));
    }
  }, []);

  useEffect(() => {
    let active = true;
    void window.jobApplyPro.workbench.getStatus().then((next) => {
      if (active) setStatus(next);
      if (next.state === "ready") void refreshWorkflows();
    });
    const unsubscribe = window.jobApplyPro.workbench.onStatus((next) => {
      if (!active) return;
      setStatus(next);
      if (next.state === "ready") void refreshWorkflows();
    });
    return () => {
      active = false;
      unsubscribe();
    };
  }, [refreshWorkflows]);

  useEffect(
    () => window.jobApplyPro.workbench.onUpdateStatus(setUpdateStatus),
    [],
  );

  useEffect(
    () =>
      window.jobApplyPro.workbench.onDesktopNotificationStatus(
        setNotificationStatus,
      ),
    [],
  );

  useEffect(
    () =>
      window.jobApplyPro.workbench.onDesktopNotificationActivated(
        focusNotificationDestination,
      ),
    [focusNotificationDestination],
  );

  useEffect(() => {
    if (status.state !== "ready") return;
    const timer = window.setInterval(() => void refreshWorkflows(), 2_000);
    return () => window.clearInterval(timer);
  }, [refreshWorkflows, status.state]);

  useEffect(() => {
    activeProfileId.current = profileId;
  }, [profileId]);

  useEffect(() => {
    if (status.state !== "ready" || !profileId || selected) return;
    let active = true;
    void window.jobApplyPro.workbench
      .getCandidateKnowledge(profileId)
      .then((snapshot) => {
        if (active && activeProfileId.current === profileId) {
          setKnowledge(snapshot);
        }
      })
      .catch((caught: unknown) => {
        if (active && activeProfileId.current === profileId) {
          setError(readableError(caught));
        }
      });
    return () => {
      active = false;
    };
  }, [profileId, selected, status.state]);

  useEffect(() => {
    if (status.state !== "ready" || !selected) return;

    let active = true;
    const selectedApplicationId = selected.application_id;
    const selectedProfileId = selected.profile_id;

    activeProfileId.current = selectedProfileId;
    setProfileId(selectedProfileId);
    setProfile((current) =>
      current?.id === selectedProfileId ? current : null,
    );
    setKnowledge((current) =>
      current?.profile_id === selectedProfileId ? current : null,
    );
    setAnswerApplicationId(selectedApplicationId);
    setApplicationAnswers([]);
    setAnswerHistory({});
    setFieldBindings([]);
    setFieldExecutions([]);
    setFieldCoverage(null);
    setFieldBindingPreview(null);
    setDetectedControlKey("");
    setTailoredDocument(null);
    setDocumentSelection(null);
    setLinkedInJobIdentity(null);
    setLinkedInJobPosting(null);
    setChallengeSuggestions([]);
    setIngestionWarnings([]);
    setError(null);

    void Promise.all([
      window.jobApplyPro.workbench.getCandidateKnowledge(selectedProfileId),
      window.jobApplyPro.workbench.listApplicationAnswers(
        selectedApplicationId,
      ),
      window.jobApplyPro.workbench.listApplicationFieldBindings(
        selectedApplicationId,
      ),
      window.jobApplyPro.workbench.listApplicationFieldExecutions(
        selectedApplicationId,
      ),
    ])
      .then(([nextKnowledge, answers, bindings, executions]) => {
        if (!active) return;
        setKnowledge(nextKnowledge);
        setApplicationAnswers(answers);
        setFieldBindings(bindings);
        setFieldExecutions(executions);
      })
      .catch((caught: unknown) => {
        if (active) setError(readableError(caught));
      });

    return () => {
      active = false;
    };
  }, [selected?.application_id, selected?.profile_id, status.state]);

  const metrics = useMemo(() => {
    const activeBrowsers = browserSessions.filter((item) =>
      ["ACTIVE", "USER_TAKEOVER"].includes(item.state),
    ).length;
    const proposedClaims =
      knowledge?.claims.filter(
        (claim) => claim.verification_status === "PROPOSED",
      ).length ?? 0;
    const active = workflows.filter(
      (item) => !["CLOSED", "FAILED_TERMINAL"].includes(item.state),
    ).length;
    return [
      {
        label: "Durable workflows",
        value: workflows.length,
        detail: "Stored in local SQLite",
      },
      { label: "Active", value: active, detail: "Saved local workflows" },
      {
        label: "Claims to review",
        value: proposedClaims,
        detail: "Unverified facts stay locked out",
      },
      {
        label: "Messages analyzed",
        value: communicationSummary?.analyzed_messages ?? 0,
        detail: `${communicationSummary?.review_required ?? 0} need review · ${activeBrowsers} browsers`,
      },
    ];
  }, [browserSessions, communicationSummary, knowledge, workflows]);

  function selectCandidateProfile(nextProfileId: string) {
    if (busy || !availableProfiles.some((item) => item.id === nextProfileId)) {
      return;
    }
    clearCandidateContext(
      nextProfileId,
      workflows.find((item) => item.profile_id === nextProfileId)
        ?.workflow_id ?? null,
    );
    setShowProfileForm(false);
  }

  function clearCandidateContext(
    nextProfileId: string,
    nextWorkflowId: string | null,
  ) {
    refreshContextEpoch.current += 1;
    activeProfileId.current = nextProfileId;
    setProfileId(nextProfileId);
    setProfile((current) => (current?.id === nextProfileId ? current : null));
    setSelectedId(nextWorkflowId);
    setKnowledge(null);
    setAnswerApplicationId(null);
    setAnswerHistory({});
    setApplicationAnswers([]);
    setFieldBindings([]);
    setFieldExecutions([]);
    setFieldCoverage(null);
    setFieldBindingPreview(null);
    setDetectedControlKey("");
    setTailoredDocument(null);
    setDocumentSelection(null);
    setLinkedInJobIdentity(null);
    setLinkedInJobPosting(null);
    setChallengeSuggestions([]);
    setIngestionWarnings([]);
    setError(null);
    setRefreshError(null);
  }

  async function createProfile(form: FormData) {
    setBusy(true);
    setError(null);
    try {
      const created = await window.jobApplyPro.workbench.createCandidate({
        display_name: String(form.get("display_name")),
        contact: {
          full_name: String(form.get("full_name")),
          email: String(form.get("email")),
        },
      });
      setCandidateSummaries((current) => [
        { id: created.id, display_name: created.display_name },
        ...current.filter((item) => item.id !== created.id),
      ]);
      clearCandidateContext(created.id, null);
      setProfile(created);
      setShowProfileForm(false);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function createEncryptedBackup() {
    setBusy(true);
    setError(null);
    try {
      const backup = await window.jobApplyPro.workbench.createBackup(
        "Manual desktop backup",
      );
      setBackups((current) => [backup, ...current]);
      await refreshWorkflows();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function verifyEncryptedBackup(backupId: string) {
    setBusy(true);
    setError(null);
    try {
      const result = await window.jobApplyPro.workbench.verifyBackup(backupId);
      if (!result.valid) {
        throw new Error(
          `Backup verification failed: ${result.reasons.join(", ")}`,
        );
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function createDailyBackupSchedule() {
    setBusy(true);
    setError(null);
    try {
      const schedule = await window.jobApplyPro.workbench.createBackupSchedule(
        "Daily encrypted backup",
        24,
      );
      setBackupSchedules((current) => [schedule, ...current]);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function stageLatestRestore(backupId: string) {
    setBusy(true);
    setError(null);
    try {
      setRestorePlan(await window.jobApplyPro.workbench.stageRestore(backupId));
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function applyStagedRestore(plan: RestorePlan) {
    setBusy(true);
    setError(null);
    try {
      const applied = await window.jobApplyPro.workbench.applyRestore(
        plan.id,
        plan.fingerprint,
      );
      if (applied) {
        setRestorePlan({
          ...plan,
          status: "APPLIED",
          applied_at: new Date().toISOString(),
        });
        await refreshWorkflows();
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function exportDiagnostics() {
    setBusy(true);
    setError(null);
    try {
      setDiagnosticPath(
        await window.jobApplyPro.workbench.exportSupportDiagnostics(),
      );
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function checkForUpdates() {
    setBusy(true);
    setError(null);
    try {
      setUpdateStatus(await window.jobApplyPro.workbench.checkForUpdates());
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function downloadUpdate() {
    setBusy(true);
    setError(null);
    try {
      setUpdateStatus(await window.jobApplyPro.workbench.downloadUpdate());
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function startWorkflow(form: FormData) {
    if (profileId === null) return;
    setBusy(true);
    setError(null);
    try {
      const started = await window.jobApplyPro.workbench.startMockWorkflow({
        profile_id: profileId,
        employer: String(form.get("employer")),
        title: String(form.get("title")),
      });
      await refreshWorkflows();
      setSelectedId(started.workflow_id);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function control(action: WorkflowControlAction) {
    if (
      selected === null ||
      !(selected.allowed_controls ?? []).includes(action)
    )
      return;
    setBusy(true);
    setError(null);
    try {
      const updated = await window.jobApplyPro.workbench.controlWorkflow(
        selected.workflow_id,
        action,
      );
      setWorkflows((current) =>
        current.map((item) =>
          item.workflow_id === updated.workflow_id ? updated : item,
        ),
      );
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function reconcileBrowserField(operationId: string, sessionId: string) {
    setBusy(true);
    setReconciliationMessage(null);
    try {
      const result = await window.jobApplyPro.workbench.reconcileBrowserField(
        operationId,
        sessionId,
      );
      if (result) {
        setReconciliationMessage(result.notice);
        await refreshWorkflows();
      }
      setError(null);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function reconcileBrowserNavigation(
    operationId: string,
    sessionId: string,
  ) {
    setBusy(true);
    setReconciliationMessage(null);
    try {
      const result =
        await window.jobApplyPro.workbench.reconcileBrowserNavigation(
          operationId,
          sessionId,
        );
      if (result) {
        setReconciliationMessage(result.notice);
        await refreshWorkflows();
      }
      setError(null);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function reconcileBrowserUpload(
    operationId: string,
    sessionId: string,
  ) {
    setBusy(true);
    setReconciliationMessage(null);
    try {
      const result = await window.jobApplyPro.workbench.reconcileBrowserUpload(
        operationId,
        sessionId,
      );
      if (result) {
        setReconciliationMessage(result.notice);
        await refreshWorkflows();
      }
      setError(null);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function reconcileBrowserSubmission(
    operationId: string,
    sessionId: string,
  ) {
    setBusy(true);
    setReconciliationMessage(null);
    try {
      const result =
        await window.jobApplyPro.workbench.reconcileBrowserSubmission(
          operationId,
          sessionId,
        );
      if (result) {
        setReconciliationMessage(result.notice);
        const run = supervisedPortalRuns.find(
          (item) => item.browser_session_id === sessionId,
        );
        if (!run) {
          setError(
            "Submission reconciliation was recorded, but its supervised run is not loaded. Refresh the selected workflow and capture the current confirmation page.",
          );
          await refreshWorkflows();
          return;
        }
        try {
          const updated =
            await window.jobApplyPro.workbench.captureSupervisedPortal(
              run.id,
              run.page_fingerprint,
            );
          setSupervisedPortalRuns((current) =>
            current.map((item) => (item.id === updated.id ? updated : item)),
          );
          if (updated.state !== "SUBMISSION_CONFIRMED") {
            setError(
              "Submission reconciliation was recorded, but the current-page capture did not confirm the supervised run. Return to the exact provider confirmation page and capture again; do not resubmit.",
            );
            await refreshWorkflows();
            return;
          }
          setReconciliationMessage(
            `${result.notice} The supervised portal run is now confirmed and stopped.`,
          );
        } catch (caught) {
          setError(
            `Submission reconciliation was recorded, but the supervised run still needs a current-page capture: ${readableError(caught)}`,
          );
          await refreshWorkflows();
          return;
        }
        await refreshWorkflows();
      }
      setError(null);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function importResume(form: FormData) {
    if (!profileId) return;
    const input: CandidateDocumentImportInput = {
      variant_label: String(form.get("variant_label")),
      job_family_tags: String(form.get("job_family_tags"))
        .split(",")
        .map((value) => value.trim())
        .filter(Boolean),
      is_primary: form.get("is_primary") === "on",
    };
    setBusy(true);
    setError(null);
    try {
      const result = await window.jobApplyPro.workbench.selectAndImportResume(
        profileId,
        input,
      );
      if (result) {
        setKnowledge(result.snapshot);
        setIngestionWarnings(result.extraction.warnings);
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function previewDocumentSelection(form: FormData) {
    const input: DocumentSelectionRequest = {
      application_id: String(form.get("application_id")),
      kind: "RESUME",
      preferred_tags: String(form.get("preferred_tags"))
        .split(",")
        .map((value) => value.trim())
        .filter(Boolean),
      excluded_document_ids: [],
      prefer_primary: form.get("prefer_primary") === "on",
    };
    setBusy(true);
    setError(null);
    try {
      const preview =
        await window.jobApplyPro.workbench.previewDocumentSelection(input);
      setDocumentSelection({ input, preview });
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function approveDocumentSelection(documentVersionId: string) {
    if (!documentSelection) return;
    setBusy(true);
    setError(null);
    try {
      const approved =
        await window.jobApplyPro.workbench.approveDocumentSelection(
          documentSelection.input,
          documentVersionId,
          documentSelection.preview.review_fingerprint,
        );
      if (approved) {
        await refreshWorkflows();
        const preview =
          await window.jobApplyPro.workbench.previewDocumentSelection(
            documentSelection.input,
          );
        setDocumentSelection({ input: documentSelection.input, preview });
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function reviewClaim(claimId: string, approved: boolean) {
    if (!profileId) return;
    setBusy(true);
    setError(null);
    try {
      await window.jobApplyPro.workbench.reviewCandidateClaim(
        claimId,
        approved,
      );
      await refreshKnowledge(profileId);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  function reviewedAnswerInput(form: FormData): AnswerLibraryInput {
    return {
      question: String(form.get("question")),
      canonical_field: String(form.get("canonical_field")),
      answer: String(form.get("answer")),
      evidence_claim_ids: form
        .getAll("evidence_claim_ids")
        .map((value) => String(value)),
      confidence: Number(form.get("confidence")),
      approved: form.get("approved") === "on",
      locked: form.get("locked") === "on",
      reuse_permission: String(
        form.get("reuse_permission"),
      ) as AnswerLibraryInput["reuse_permission"],
      provenance: {},
    };
  }

  async function createAnswer(form: FormData) {
    if (!profileId) return;
    setBusy(true);
    setError(null);
    try {
      const saved = await window.jobApplyPro.workbench.createAnswer(
        profileId,
        reviewedAnswerInput(form),
      );
      if (saved) await refreshKnowledge(profileId);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function updateAnswer(
    answerId: string,
    expectedRevision: number,
    form: FormData,
  ) {
    if (!profileId) return;
    setBusy(true);
    setError(null);
    try {
      const saved = await window.jobApplyPro.workbench.updateAnswer(
        answerId,
        expectedRevision,
        reviewedAnswerInput(form),
      );
      if (saved) {
        await refreshKnowledge(profileId);
        setAnswerHistory((current) => {
          const next = { ...current };
          delete next[answerId];
          return next;
        });
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function toggleAnswerHistory(answerId: string) {
    if (answerHistory[answerId]) {
      setAnswerHistory((current) => {
        const next = { ...current };
        delete next[answerId];
        return next;
      });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const revisions =
        await window.jobApplyPro.workbench.listAnswerRevisions(answerId);
      setAnswerHistory((current) => ({ ...current, [answerId]: revisions }));
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function draftApplicationAnswer(form: FormData) {
    const input: ApplicationAnswerDraftInput = {
      application_id: String(form.get("application_id")),
      question: String(form.get("question")),
      canonical_field: String(form.get("canonical_field")),
      answer_kind: String(
        form.get("answer_kind"),
      ) as ApplicationAnswerDraftInput["answer_kind"],
      choices: String(form.get("choices") ?? "")
        .split("\n")
        .map((choice) => choice.trim())
        .filter(Boolean),
      minimum_number: form.get("minimum_number")
        ? Number(form.get("minimum_number"))
        : null,
      maximum_number: form.get("maximum_number")
        ? Number(form.get("maximum_number"))
        : null,
      earliest_date: String(form.get("earliest_date") ?? "") || null,
      latest_date: String(form.get("latest_date") ?? "") || null,
      character_limit: Number(form.get("character_limit")),
      allow_ai: form.get("allow_ai") === "on",
      external_ai_consent: form.get("external_ai_consent") === "on",
      reuse_permission: String(
        form.get("reuse_permission"),
      ) as ApplicationAnswerDraftInput["reuse_permission"],
    };
    setBusy(true);
    setError(null);
    try {
      await window.jobApplyPro.workbench.draftApplicationAnswer(input);
      setAnswerApplicationId(input.application_id);
      setApplicationAnswers(
        await window.jobApplyPro.workbench.listApplicationAnswers(
          input.application_id,
        ),
      );
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function reviewApplicationAnswer(
    answerId: string,
    revision: number,
    form: FormData,
  ) {
    if (!answerApplicationId) return;
    const input: ApplicationAnswerReviewInput = {
      answer: String(form.get("answer")),
      evidence_claim_ids: form
        .getAll("evidence_claim_ids")
        .map((value) => String(value)),
      confidence: Number(form.get("confidence")),
      reuse_permission: String(
        form.get("reuse_permission"),
      ) as ApplicationAnswerReviewInput["reuse_permission"],
    };
    setBusy(true);
    setError(null);
    try {
      const saved = await window.jobApplyPro.workbench.reviewApplicationAnswer(
        answerId,
        revision,
        input,
      );
      if (saved) {
        setApplicationAnswers(
          await window.jobApplyPro.workbench.listApplicationAnswers(
            answerApplicationId,
          ),
        );
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function promoteApplicationAnswer(answerId: string, revision: number) {
    if (!answerApplicationId || !profileId) return;
    setBusy(true);
    setError(null);
    try {
      const promoted =
        await window.jobApplyPro.workbench.promoteApplicationAnswer(
          answerId,
          revision,
        );
      if (promoted) {
        await refreshKnowledge(profileId);
        setApplicationAnswers(
          await window.jobApplyPro.workbench.listApplicationAnswers(
            answerApplicationId,
          ),
        );
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function previewApplicationFieldBinding(form: FormData) {
    const detectedKey = String(form.get("detected_control_key") ?? "");
    const detected = latestSupervisedRun?.observed_controls.find(
      (control) => control.control_key === detectedKey,
    );
    const detectedGreenhouseContract =
      detected && latestSupervisedRun?.portal === "GREENHOUSE"
        ? latestSupervisedRun.greenhouse_form?.controls.find(
            (item) =>
              item.control_key === detected.control_key &&
              item.action === "REVIEW_FIELD",
          )
        : null;
    const input: ApplicationFieldBindingPreviewInput = {
      application_answer_id: String(form.get("application_answer_id")),
      observed_field: detected
        ? {
            portal: latestSupervisedRun!.portal,
            page_fingerprint: latestSupervisedRun!.page_fingerprint,
            control_key: detected.control_key,
            control_kind: (detected.kind === "CUSTOM" &&
            detectedGreenhouseContract
              ? "SINGLE_SELECT_WIDGET"
              : detected.kind) as ApplicationFieldBindingPreviewInput["observed_field"]["control_kind"],
            label:
              detected.label ||
              detected.group_label ||
              detected.field_name ||
              "Observed " + detected.kind.toLowerCase() + " control",
            required: detected.required,
            options: detected.options.map(
              (option) => option.label || option.value,
            ),
            character_limit: detected.character_limit ?? null,
            minimum_number: detected.minimum_number ?? null,
            maximum_number: detected.maximum_number ?? null,
            earliest_date: detected.earliest_date ?? null,
            latest_date: detected.latest_date ?? null,
            legal_attestation: detected.legal_attestation,
          }
        : {
            portal: String(form.get("portal")),
            page_fingerprint: String(form.get("page_fingerprint")),
            control_key: String(form.get("control_key")),
            control_kind: String(
              form.get("control_kind"),
            ) as ApplicationFieldBindingPreviewInput["observed_field"]["control_kind"],
            label: String(form.get("label")),
            required: form.get("required") === "on",
            options: String(form.get("options") ?? "")
              .split("\n")
              .map((value) => value.trim())
              .filter(Boolean),
            character_limit: form.get("character_limit")
              ? Number(form.get("character_limit"))
              : null,
            minimum_number: form.get("minimum_number")
              ? Number(form.get("minimum_number"))
              : null,
            maximum_number: form.get("maximum_number")
              ? Number(form.get("maximum_number"))
              : null,
            earliest_date: String(form.get("earliest_date") ?? "") || null,
            latest_date: String(form.get("latest_date") ?? "") || null,
            legal_attestation: form.get("legal_attestation") === "on",
          },
    };
    setBusy(true);
    setError(null);
    try {
      const preview =
        await window.jobApplyPro.workbench.previewApplicationFieldBinding(
          input,
        );
      setFieldBindingPreview({ input, preview });
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function approveApplicationFieldBinding() {
    if (!fieldBindingPreview || !answerApplicationId) return;
    setBusy(true);
    setError(null);
    try {
      const saved =
        await window.jobApplyPro.workbench.approveApplicationFieldBinding(
          fieldBindingPreview.input,
          fieldBindingPreview.preview.answer_revision,
          fieldBindingPreview.preview.review_fingerprint,
          fieldBindingPreview.preview.proposed_permission === "AUTOFILL_ALLOWED"
            ? "AUTOFILL_ALLOWED"
            : "REVIEW_REQUIRED",
        );
      if (saved) {
        setFieldBindings(
          await window.jobApplyPro.workbench.listApplicationFieldBindings(
            answerApplicationId,
          ),
        );
        setFieldBindingPreview(null);
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function executeApplicationField(binding: ApplicationFieldBinding) {
    if (
      !latestSupervisedRun ||
      !selected ||
      binding.application_id !== selected.application_id ||
      latestSupervisedRun.workflow_id !== selected.workflow_id ||
      stepInFlight.current
    )
      return;
    const run = latestSupervisedRun;
    if (stepCaptureRequired.includes(run.id)) {
      setError(
        "Capture the current step before reviewing another application action.",
      );
      return;
    }
    const scope = stepScope.current.revision;
    stepInFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      const execution =
        await window.jobApplyPro.workbench.executeApplicationField(
          run.id,
          binding.id,
          run.page_fingerprint,
          run.portal === "GREENHOUSE"
            ? (run.greenhouse_form?.review_fingerprint ?? null)
            : null,
          binding.application_id,
          binding.control_key,
        );
      if (!execution) return;
      setStepCaptureRequired((current) => [...new Set([...current, run.id])]);
      if (stepScope.current.revision !== scope) return;
      if (
        execution.application_id !== binding.application_id ||
        execution.binding_id !== binding.id ||
        execution.supervised_run_id !== run.id ||
        execution.browser_session_id !== run.browser_session_id ||
        execution.control_key !== binding.control_key ||
        execution.page_fingerprint_before !== run.page_fingerprint
      )
        throw new Error(
          "The field result did not match this application. Do not retry; capture current evidence.",
        );
      setFieldExecutions((current) => [execution, ...current]);
      setFieldCoverage(null);
      setFieldBindingPreview(null);
      const refreshed =
        await window.jobApplyPro.workbench.listSupervisedPortalRuns();
      if (stepScope.current.revision !== scope) return;
      setSupervisedPortalRuns(refreshed);
      setError(
        execution.verified
          ? "Reviewed field verified. Capture the current step and review a new plan before another action."
          : "Field outcome is not verified. Do not retry; capture current evidence before another action.",
      );
    } catch (caught) {
      setStepCaptureRequired((current) => [...new Set([...current, run.id])]);
      if (stepScope.current.revision === scope) setError(readableError(caught));
    } finally {
      stepInFlight.current = false;
      setBusy(false);
    }
  }

  function reviewGreenhouseField(controlKey: string) {
    setDetectedControlKey(controlKey);
    setFieldBindingPreview(null);
    const fieldBindingSection = document.getElementById(
      "observed-field-binding",
    );
    if (typeof fieldBindingSection?.scrollIntoView === "function") {
      fieldBindingSection.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    }
  }

  async function reviewApplicationFieldCoverage() {
    if (!latestSupervisedRun || !answerApplicationId) return;
    setBusy(true);
    setError(null);
    try {
      setFieldCoverage(
        await window.jobApplyPro.workbench.reviewApplicationFieldCoverage(
          latestSupervisedRun.id,
          answerApplicationId,
        ),
      );
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function previewTailoredDocument(form: FormData) {
    const input: TailoredDocumentRequest = {
      application_id: String(form.get("application_id")),
      kind: String(form.get("kind")) as TailoredDocumentRequest["kind"],
      output_format: String(
        form.get("output_format"),
      ) as TailoredDocumentRequest["output_format"],
      variant_label: String(form.get("variant_label")),
      max_claims: 12,
      template: String(
        form.get("template"),
      ) as TailoredDocumentRequest["template"],
      ranking_mode: String(
        form.get("ranking_mode"),
      ) as TailoredDocumentRequest["ranking_mode"],
      external_ai_consent: form.get("external_ai_consent") === "on",
    };
    setBusy(true);
    setError(null);
    try {
      const preview =
        await window.jobApplyPro.workbench.previewTailoredDocument(input);
      setTailoredDocument({ input, preview });
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function generateTailoredDocument() {
    if (!tailoredDocument || !profileId) return;
    setBusy(true);
    setError(null);
    try {
      const generated =
        await window.jobApplyPro.workbench.generateTailoredDocument(
          tailoredDocument.input,
          tailoredDocument.preview.review_fingerprint,
        );
      if (generated) {
        await refreshKnowledge(profileId);
        setTailoredDocument(null);
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function prepareReferencePortal(form: FormData) {
    if (!profileId) return;
    setBusy(true);
    setError(null);
    try {
      const run = await window.jobApplyPro.workbench.prepareReferencePortal({
        profile_id: profileId,
        portal_origin: String(form.get("portal_origin")),
        query: String(form.get("query")),
        minimum_fit_score: 0.5,
      });
      setPortalRuns((current) => [
        run,
        ...current.filter((item) => item.id !== run.id),
      ]);
      await refreshWorkflows();
      setSelectedId(run.workflow_id);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function confirmReferencePortal(run: PortalRunSnapshot) {
    setBusy(true);
    setError(null);
    try {
      const completed =
        await window.jobApplyPro.workbench.confirmReferencePortal(
          run.id,
          run.review_fingerprint,
        );
      setPortalRuns((current) =>
        current.map((item) => (item.id === completed.id ? completed : item)),
      );
      await refreshWorkflows();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function startSupervisedPortal(form: FormData) {
    if (!selected) {
      setError(
        "Select a workflow before starting supervised portal execution.",
      );
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const portal = String(form.get("portal")) as PortalKind;
      const origins = String(form.get("allowed_origins") ?? "")
        .split(/[\n,]/)
        .map((value) => value.trim())
        .filter(Boolean);
      const run = await window.jobApplyPro.workbench.startSupervisedPortal({
        workflow_id: selected.workflow_id,
        portal,
        start_url: String(form.get("start_url")),
        profile_name: String(form.get("profile_name")),
        engine: "msedge",
        allowed_origins: origins,
      });
      setSupervisedPortalRuns((current) => [
        run,
        ...current.filter((item) => item.id !== run.id),
      ]);
      await refreshWorkflows();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function captureSupervisedPortal(run: SupervisedPortalRunSnapshot) {
    setBusy(true);
    setError(null);
    try {
      const updated =
        await window.jobApplyPro.workbench.captureSupervisedPortal(
          run.id,
          run.page_fingerprint,
        );
      if (
        updated.id !== run.id ||
        updated.browser_session_id !== run.browser_session_id ||
        updated.workflow_id !== run.workflow_id
      )
        throw new Error("The capture did not match this run.");
      setStepCaptureRequired((current) =>
        current.filter((id) => id !== run.id),
      );
      setSupervisedPortalRuns((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setLinkedInJobIdentity(null);
      setLinkedInJobPosting(null);
      await refreshWorkflows();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function reviewLinkedInJobIdentity(run: SupervisedPortalRunSnapshot) {
    setBusy(true);
    setError(null);
    try {
      const review =
        await window.jobApplyPro.workbench.reviewLinkedInJobIdentity(run.id);
      if (
        review.run_id !== run.id ||
        review.browser_session_id !== run.browser_session_id ||
        review.page_fingerprint !== run.page_fingerprint
      ) {
        throw new Error(
          "LinkedIn job identity review did not match the selected captured page.",
        );
      }
      setLinkedInJobIdentity(review);
    } catch (caught) {
      setLinkedInJobIdentity(null);
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function reviewLinkedInJobPosting(run: SupervisedPortalRunSnapshot) {
    setBusy(true);
    setError(null);
    setLinkedInJobPosting(null);
    try {
      const review =
        await window.jobApplyPro.workbench.reviewLinkedInJobPosting(run.id);
      if (
        review.run_id !== run.id ||
        review.browser_session_id !== run.browser_session_id ||
        review.page_fingerprint !== run.page_fingerprint ||
        review.source_url !== run.current_url
      ) {
        throw new Error(
          "LinkedIn job posting review did not match the selected captured page.",
        );
      }
      setLinkedInJobPosting(review);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function navigateSupervisedPortalLink(
    run: SupervisedPortalRunSnapshot,
    controlKey: string,
  ) {
    setBusy(true);
    setError(null);
    try {
      const updated =
        await window.jobApplyPro.workbench.navigateSupervisedPortalLink(
          run.id,
          controlKey,
          run.page_fingerprint,
        );
      if (updated) {
        setSupervisedPortalRuns((current) =>
          current.map((item) => (item.id === updated.id ? updated : item)),
        );
        await refreshWorkflows();
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function executeGreenhouseFormAction(
    run: SupervisedPortalRunSnapshot,
    action: "REVIEW_DOCUMENT_UPLOAD" | "REVIEW_NAVIGATION",
    controlKey: string,
  ) {
    if (
      !selected ||
      selected.workflow_id !== run.workflow_id ||
      !run.greenhouse_form
    ) {
      setError(
        "Select the matching application and capture the current Greenhouse page before reviewing this action.",
      );
      return;
    }
    if (stepInFlight.current) return;
    if (stepCaptureRequired.includes(run.id)) {
      setError(
        "Capture the current step before reviewing another application action.",
      );
      return;
    }
    const scope = stepScope.current.revision;
    stepInFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      const updated =
        await window.jobApplyPro.workbench.executeGreenhouseFormAction({
          application_id: selected.application_id,
          run_id: run.id,
          action,
          control_key: controlKey,
          form_review_fingerprint: run.greenhouse_form.review_fingerprint,
        });
      if (updated) {
        setStepCaptureRequired((current) => [...new Set([...current, run.id])]);
        if (stepScope.current.revision !== scope) return;
        if (
          updated.id !== run.id ||
          updated.browser_session_id !== run.browser_session_id ||
          updated.workflow_id !== run.workflow_id ||
          updated.portal !== "GREENHOUSE"
        )
          throw new Error(
            "The form result did not match this application. Do not retry; capture current evidence.",
          );
        setFieldCoverage(null);
        setFieldBindingPreview(null);
        setSupervisedPortalRuns((current) =>
          current.map((item) => (item.id === updated.id ? updated : item)),
        );
        setError(
          "Step completed. Capture the current step and review a new plan before another action.",
        );
      }
    } catch (caught) {
      setStepCaptureRequired((current) => [...new Set([...current, run.id])]);
      if (stepScope.current.revision === scope) setError(readableError(caught));
    } finally {
      stepInFlight.current = false;
      setBusy(false);
    }
  }

  async function submitSupervisedPortal(run: SupervisedPortalRunSnapshot) {
    setBusy(true);
    setError(null);
    try {
      const updated = await window.jobApplyPro.workbench.submitSupervisedPortal(
        run.id,
        run.page_fingerprint,
        run.portal === "GREENHOUSE"
          ? (run.greenhouse_form?.review_fingerprint ?? null)
          : null,
      );
      if (updated) {
        setSupervisedPortalRuns((current) =>
          current.map((item) => (item.id === updated.id ? updated : item)),
        );
        await refreshWorkflows();
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function stopSupervisedPortal(run: SupervisedPortalRunSnapshot) {
    setBusy(true);
    setError(null);
    try {
      const updated = await window.jobApplyPro.workbench.stopSupervisedPortal(
        run.id,
      );
      setSupervisedPortalRuns((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      await refreshWorkflows();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function detectChallenge() {
    if (!selected) return;
    const browser = browserSessions.find(
      (item) => item.workflow_id === selected.workflow_id,
    );
    if (!browser) {
      setError("This workflow has no browser session to inspect.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const challenge = await window.jobApplyPro.workbench.detectChallenge({
        workflow_id: selected.workflow_id,
        browser_session_id: browser.id,
      });
      setChallengeSessions((current) => [
        challenge,
        ...current.filter((item) => item.id !== challenge.id),
      ]);
      setChallengeSuggestions(
        await window.jobApplyPro.workbench.getChallengeSuggestions(
          challenge.id,
        ),
      );
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function answerChallenge(sessionId: string, form: FormData) {
    setBusy(true);
    setError(null);
    try {
      const updated = await window.jobApplyPro.workbench.answerChallenge(
        sessionId,
        {
          question_id: String(form.get("question_id")),
          value: String(form.get("value")),
        },
      );
      setChallengeSessions((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function finishChallenge(challenge: ChallengeSessionSnapshot) {
    setBusy(true);
    setError(null);
    try {
      const updated =
        challenge.status === "INTERVENTION_REQUIRED"
          ? await window.jobApplyPro.workbench.completeChallengeIntervention(
              challenge.id,
              challenge.detection.page_fingerprint,
            )
          : await window.jobApplyPro.workbench.completeChallenge(
              challenge.id,
              challenge.review_fingerprint ?? "",
            );
      setChallengeSessions((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      await refreshWorkflows();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  const latestPortalRun =
    portalRuns.find((run) => run.workflow_id === selected?.workflow_id) ?? null;
  const savedPortalProfiles = useMemo(() => {
    const sessions = new Map(
      browserSessions.map((session) => [session.id, session]),
    );
    const profiles = new Map<
      string,
      {
        profileName: string;
        engine: BrowserSessionSnapshot["engine"];
        portal: PortalKind;
        allowedOrigins: string[];
        lastUsedAt: string;
        reusable: boolean;
        lifecycleState: BrowserProfileSnapshot["state"] | "UNKNOWN";
        pendingCleanupId: string | null;
        signature: string;
      }
    >();
    const lifecycle = new Map(
      browserProfiles.map((profile) => [
        `${profile.engine}:${profile.profile_name.toLowerCase()}`,
        profile,
      ]),
    );
    for (const run of supervisedPortalRuns) {
      const session = sessions.get(run.browser_session_id);
      if (!session) continue;
      const origins = [...session.allowed_origins].sort();
      const key = `${session.engine}:${session.profile_name.toLowerCase()}`;
      const signature = JSON.stringify([
        session.profile_name,
        run.portal,
        origins,
      ]);
      const existing = profiles.get(key);
      if (existing) {
        if (existing.signature !== signature) existing.reusable = false;
        if (run.updated_at > existing.lastUsedAt) {
          existing.lastUsedAt = run.updated_at;
        }
        continue;
      }
      profiles.set(key, {
        profileName: session.profile_name,
        engine: session.engine,
        portal: run.portal,
        allowedOrigins: origins,
        lastUsedAt: run.updated_at,
        reusable: lifecycle.get(key)?.state === "AVAILABLE",
        lifecycleState: lifecycle.get(key)?.state ?? "UNKNOWN",
        pendingCleanupId: lifecycle.get(key)?.pending_cleanup_id ?? null,
        signature,
      });
    }
    return [...profiles.values()]
      .sort((left, right) => right.lastUsedAt.localeCompare(left.lastUsedAt))
      .slice(0, 12);
  }, [browserProfiles, browserSessions, supervisedPortalRuns]);
  const latestSupervisedRun =
    supervisedPortalRuns.find(
      (run) => run.workflow_id === selected?.workflow_id,
    ) ?? null;
  const stepScopeKey = JSON.stringify([
    selected?.profile_id,
    selected?.workflow_id,
    selected?.application_id,
    latestSupervisedRun?.id,
    latestSupervisedRun?.browser_session_id,
    latestSupervisedRun?.page_fingerprint,
    latestSupervisedRun?.current_url,
  ]);
  if (stepScope.current.key !== stepScopeKey)
    stepScope.current = {
      key: stepScopeKey,
      revision: stepScope.current.revision + 1,
    };
  const activeChallenge =
    challengeSessions.find(
      (item) => item.workflow_id === selected?.workflow_id,
    ) ?? null;
  const selectedBrowserSessionIds = new Set(
    browserSessions
      .filter((session) => session.workflow_id === selected?.workflow_id)
      .map((session) => session.id),
  );
  const unresolvedSelectedBrowserEffects =
    operations?.unresolved_external_effects.filter(
      (effect) =>
        effect.kind === "BROWSER_ACTION" &&
        effect.subject_type === "browser_session" &&
        selectedBrowserSessionIds.has(effect.subject_id),
    ) ?? [];
  const selectedCommunicationCount = communications.filter(
    (record) =>
      record.analysis.correlation.workflow_id === selected?.workflow_id,
  ).length;

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="titlebar-drag" />
        <AppMark />
        <nav aria-label="Primary">
          <span className="nav-label">Workspace</span>
          <button
            className={navigationClass("workbench-overview")}
            aria-current={
              activeNavigation === "workbench-overview" ? "location" : undefined
            }
            onClick={() => navigateWorkspace("workbench-overview")}
            type="button"
          >
            <LayoutDashboard size={18} /> <span>Workbench</span>
          </button>
          <button
            className={navigationClass("workflow-queue")}
            aria-current={
              activeNavigation === "workflow-queue" ? "location" : undefined
            }
            onClick={() => navigateWorkspace("workflow-queue")}
            type="button"
          >
            <ListChecks size={18} /> <span>Workflow queue</span>{" "}
            <b>{workflows.length}</b>
          </button>
          <button
            className={navigationClass("candidate-profiles")}
            aria-current={
              activeNavigation === "candidate-profiles" ? "location" : undefined
            }
            type="button"
            onClick={() => navigateWorkspace("candidate-profiles")}
          >
            <UserRound size={18} /> <span>Candidate profiles</span>
          </button>
          <button
            className={navigationClass("candidate-evidence")}
            aria-current={
              activeNavigation === "candidate-evidence" ? "location" : undefined
            }
            onClick={() => navigateWorkspace("candidate-evidence")}
            type="button"
          >
            <FileText size={18} /> <span>Documents</span>
          </button>
          <button
            className={navigationClass("application-portal")}
            aria-current={
              activeNavigation === "application-portal" ? "location" : undefined
            }
            onClick={() => navigateWorkspace("application-portal")}
            type="button"
          >
            <Bot size={18} /> <span>Agents</span>
          </button>
          <button
            className={navigationClass("communication-scheduling")}
            aria-current={
              activeNavigation === "communication-scheduling"
                ? "location"
                : undefined
            }
            onClick={() => navigateWorkspace("communication-scheduling")}
            type="button"
          >
            <Mail size={18} /> <span>Communications</span>{" "}
            <b>{communications.length}</b>
          </button>
        </nav>
        <div className="sidebar__footer">
          <div className="safety-card">
            <div className="safety-card__head">
              <ShieldCheck size={18} /> <strong>Supervised mode</strong>
            </div>
            <p>
              Final submission requires a separate native review. Provider
              writes require a configured, connected write scope and an exact
              native review fingerprint.
            </p>
          </div>
          <button
            className={navigationClass("runtime-capability-settings")}
            aria-current={
              activeNavigation === "runtime-capability-settings"
                ? "location"
                : undefined
            }
            type="button"
            onClick={() => navigateWorkspace("runtime-capability-settings")}
          >
            <Settings size={18} /> <span>Settings</span>
          </button>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div className="titlebar-drag" />
          <div className="search-box">
            <Search size={17} />
            <span>Search durable workflows and application events</span>
            <kbd>Ctrl K</kbd>
          </div>
          <div className={`runtime-badge runtime-badge--${status.state}`}>
            <i />{" "}
            {status.state === "ready" ? "Backend connected" : status.state}
          </div>
        </header>

        <div className="workspace">
          <section className="hero-row" id="workbench-overview" tabIndex={-1}>
            <div>
              <span className="eyebrow">Local-first application workspace</span>
              <h1>Supervised application workbench</h1>
              <p>{status.message}</p>
            </div>
            <div className="hero-actions">
              <button
                className="button button--secondary"
                disabled={
                  busy ||
                  !(selected?.allowed_controls ?? []).includes(
                    selected?.state === "USER_TAKEOVER" ? "RESUME" : "PAUSE",
                  )
                }
                onClick={() =>
                  void control(
                    selected?.state === "USER_TAKEOVER" ? "RESUME" : "PAUSE",
                  )
                }
                type="button"
              >
                {selected?.state === "USER_TAKEOVER" ? (
                  <Play size={17} />
                ) : (
                  <Pause size={17} />
                )}
                {selected?.state === "USER_TAKEOVER" ? "Resume" : "Pause"}
              </button>
              <button
                className="button button--primary"
                disabled={
                  busy ||
                  !(selected?.allowed_controls ?? []).includes("ADVANCE")
                }
                onClick={() => void control("ADVANCE")}
                type="button"
              >
                <Play size={17} /> Advance mock run
              </button>
            </div>
          </section>

          <section className="foundation-banner">
            <span className="foundation-banner__icon">
              <Gauge size={20} />
            </span>
            <div>
              <strong>Saved-job launch and application review</strong>
              <p>
                Saved-job launch, multi-page application runs, and scheduled
                continuation use your reviewed job, account, resume, and
                answers. Final submission has its own review. Live provider
                validation is still pending; unknown fields and uncertain
                outcomes stop the run.
              </p>
            </div>
            <span className="status-pill status-pill--safe">
              Governed & supervised
            </span>
          </section>

          {error || refreshError ? (
            <div className="error-banner" role="alert">
              <AlertTriangle size={17} />
              <div>
                <strong>Action needs attention</strong>
                <span>
                  {error ?? refreshError} Your saved workflow state was not
                  discarded.
                </span>
              </div>
              <button
                onClick={() => {
                  setError(null);
                  setRefreshError(null);
                }}
                type="button"
              >
                Dismiss
              </button>
            </div>
          ) : null}

          {ingestionWarnings.length ? (
            <div className="warning-banner" role="status">
              <AlertTriangle size={17} />
              <div>
                <strong>Document imported with extraction notes</strong>
                <span>{ingestionWarnings.join(" ")}</span>
              </div>
              <button onClick={() => setIngestionWarnings([])} type="button">
                Dismiss
              </button>
            </div>
          ) : null}

          <ApplicationWorkspaceGuide
            workflow={selected}
            documentCount={
              knowledge && knowledge.profile_id === selected?.profile_id
                ? knowledge.documents.filter((document) => !document.archived)
                    .length
                : 0
            }
            answerCount={applicationAnswers.length}
            fieldBindingCount={fieldBindings.length}
            portalStatus={
              latestSupervisedRun?.state ?? latestPortalRun?.state ?? null
            }
            challengeStatus={activeChallenge?.status ?? null}
            messageCount={selectedCommunicationCount}
            unresolvedBrowserEffectCount={
              unresolvedSelectedBrowserEffects.length
            }
            onNavigate={(sectionId) =>
              document.getElementById(sectionId)?.scrollIntoView({
                behavior: "smooth",
                block: "start",
              })
            }
          />

          <section className="metrics-grid" aria-label="Workbench metrics">
            {metrics.map((metric, index) => (
              <article className="metric-card" key={metric.label}>
                <div
                  className={`metric-card__icon metric-card__icon--${index === 2 ? "amber" : index === 3 ? "slate" : index === 1 ? "emerald" : "indigo"}`}
                >
                  {index === 0 ? (
                    <BriefcaseBusiness />
                  ) : index === 1 ? (
                    <Activity />
                  ) : index === 2 ? (
                    <ShieldCheck />
                  ) : (
                    <Pause />
                  )}
                </div>
                <span>{metric.label}</span>
                <strong>{metric.value}</strong>
                <small>{metric.detail}</small>
              </article>
            ))}
          </section>

          <section
            className="panel notification-panel"
            id="desktop-notifications"
          >
            <div className="panel__header">
              <div>
                <h2>Actionable notifications</h2>
                <p>
                  Privacy-safe in-app alerts with optional native Windows
                  delivery
                </p>
              </div>
              <div className="notification-actions">
                <span
                  className={`status-pill ${notificationStatus?.native_enabled ? "status-pill--safe" : "status-pill--warning"}`}
                >
                  {notificationStatus?.native_enabled
                    ? "WINDOWS ALERTS ON"
                    : "WINDOWS ALERTS OFF"}
                </span>
                <button
                  className="button button--secondary"
                  disabled={
                    busy || notificationStatus?.native_supported === false
                  }
                  onClick={() =>
                    void setNativeNotificationsEnabled(
                      !(notificationStatus?.native_enabled ?? false),
                    )
                  }
                  type="button"
                >
                  <Bell size={14} />
                  {notificationStatus?.native_enabled ? "Disable" : "Enable"}
                </button>
                <button
                  aria-label="Refresh notifications"
                  className="text-button"
                  onClick={() => void refreshDesktopNotifications()}
                  type="button"
                >
                  <RefreshCw size={13} /> Refresh
                </button>
              </div>
            </div>
            {notificationStatus?.native_supported === false ? (
              <div className="notification-support-warning" role="status">
                Native notifications are unavailable on this system. In-app
                alerts remain available.
              </div>
            ) : null}
            {notificationStatus?.last_error ? (
              <div className="notification-support-warning" role="status">
                {notificationStatus.last_error}
              </div>
            ) : null}
            <div className="notification-list">
              {notificationStatus?.active_notifications.length ? (
                notificationStatus.active_notifications
                  .slice(0, 8)
                  .map((notification) => (
                    <button
                      className={`notification-item notification-item--${notification.severity}`}
                      key={notification.id}
                      onClick={() =>
                        focusNotificationDestination(notification.destination)
                      }
                      type="button"
                    >
                      <Bell size={16} />
                      <span>
                        <strong>{notification.title}</strong>
                        <small>{notification.body}</small>
                      </span>
                      <time>
                        {new Date(notification.occurred_at).toLocaleString()}
                      </time>
                    </button>
                  ))
              ) : (
                <div className="empty-state empty-state--compact">
                  No action notifications are active.
                </div>
              )}
            </div>
          </section>

          <section className="content-grid">
            <article
              className="panel panel--queue"
              id="workflow-queue"
              tabIndex={-1}
            >
              <div className="panel__header">
                <div>
                  <h2>Durable workflow queue</h2>
                  <p>
                    Refreshed from the authenticated local backend every two
                    seconds
                  </p>
                </div>
                <button
                  className="text-button"
                  onClick={() => void refreshWorkflows()}
                  type="button"
                >
                  <RefreshCw size={13} /> Refresh
                </button>
              </div>
              <div className="queue-list">
                {workflows.length === 0 ? (
                  <div className="empty-state">
                    <BriefcaseBusiness size={24} />
                    <strong>No workflows yet</strong>
                    <span>
                      Create a secure profile, then import a public job or start
                      a mock application.
                    </span>
                  </div>
                ) : (
                  workflows.map((item) => (
                    <button
                      className={`queue-item queue-item--button${selected?.workflow_id === item.workflow_id ? " queue-item--selected" : ""}`}
                      key={item.workflow_id}
                      disabled={busy}
                      onClick={() => setSelectedId(item.workflow_id)}
                      type="button"
                    >
                      <span className="company-logo">
                        {item.employer.slice(0, 1)}
                      </span>
                      <span className="queue-item__identity">
                        <strong>{item.title}</strong>
                        <span>
                          {item.employer} · {item.candidate_display_name}
                        </span>
                      </span>
                      <span className="queue-item__state">
                        <span>{stateLabels[item.state] ?? item.state}</span>
                        <small>{item.events.length} persisted events</small>
                      </span>
                      <span
                        className="progress"
                        aria-label={`${item.progress}% complete`}
                      >
                        <span style={{ width: `${item.progress}%` }} />
                      </span>
                      <b className="progress-value">{item.progress}%</b>
                    </button>
                  ))
                )}
              </div>
              {selected ? (
                <div className="queue-controls">
                  <button
                    disabled={
                      busy ||
                      !(selected.allowed_controls ?? []).includes("RETRY")
                    }
                    onClick={() => void control("RETRY")}
                    type="button"
                  >
                    <RotateCcw size={14} /> Retry checkpoint
                  </button>
                  <button
                    disabled={
                      busy ||
                      !(selected.allowed_controls ?? []).includes("TAKEOVER")
                    }
                    onClick={() => void control("TAKEOVER")}
                    type="button"
                  >
                    <UserRound size={14} /> Take over
                  </button>
                  <button
                    disabled={
                      busy ||
                      !(selected.allowed_controls ?? []).includes("STOP")
                    }
                    onClick={() => void control("STOP")}
                    type="button"
                  >
                    <CircleStop size={14} /> Stop safely
                  </button>
                </div>
              ) : null}
            </article>

            {profileId && status.state === "ready" && (
              <>
                <SearchConfigurationPanel
                  key={`search-${profileId}`}
                  profileId={profileId}
                  onSelectWorkflow={(workflowId) => {
                    setSelectedId(workflowId);
                    void refreshWorkflows();
                  }}
                />
                <RecurringConfigurationPanel
                  key={profileId}
                  profileId={profileId}
                />
                <ScheduledStepPanel
                  profileId={profileId}
                  onCaptureRequired={(runId) => {
                    setStepCaptureRequired((current) => [
                      ...new Set([...current, runId]),
                    ]);
                    void refreshWorkflows();
                  }}
                />
              </>
            )}
            <article
              className="panel setup-panel"
              id="candidate-profiles"
              tabIndex={-1}
              aria-label="Candidate profiles"
            >
              <div className="panel__header">
                <div>
                  <h2>Candidate profiles</h2>
                  <p>
                    Choose a saved candidate or create a separate encrypted
                    profile.
                  </p>
                </div>
                <ShieldCheck size={19} />
              </div>
              {availableProfiles.length > 0 ? (
                <div className="workbench-form">
                  <label htmlFor="candidate-profile-picker">
                    Active candidate profile
                  </label>
                  <select
                    id="candidate-profile-picker"
                    value={profileId ?? ""}
                    disabled={
                      busy || showProfileForm || status.state !== "ready"
                    }
                    onChange={(event) =>
                      selectCandidateProfile(event.target.value)
                    }
                  >
                    <option value="" disabled>
                      Choose a profile
                    </option>
                    {availableProfiles.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.display_name}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={
                      busy || showProfileForm || status.state !== "ready"
                    }
                    onClick={() => setShowProfileForm(true)}
                  >
                    New candidate profile
                  </button>
                </div>
              ) : null}
              {profileId && !showProfileForm ? (
                <form
                  key="mock-workflow"
                  action={(form) => void startWorkflow(form)}
                  className="workbench-form"
                >
                  <h3>Start a mock workflow</h3>
                  <p>No external portal will be contacted.</p>
                  <label>
                    Employer
                    <input
                      name="employer"
                      placeholder="Example Systems"
                      required
                      maxLength={200}
                    />
                  </label>
                  <label>
                    Role title
                    <input
                      name="title"
                      placeholder="Platform Engineer"
                      required
                      maxLength={200}
                    />
                  </label>
                  <div className="profile-confirmation">
                    <UserRound size={16} />
                    <span>
                      {profile?.display_name ??
                        availableProfiles.find((item) => item.id === profileId)
                          ?.display_name ??
                        selected?.candidate_display_name ??
                        "Recovered profile"}
                    </span>
                  </div>
                  <button
                    className="button button--primary form-submit"
                    disabled={busy || status.state !== "ready"}
                    type="submit"
                  >
                    <Play size={16} /> Start mock workflow
                  </button>
                </form>
              ) : (
                <form
                  key="create-candidate"
                  action={(form) => void createProfile(form)}
                  className="workbench-form"
                >
                  <h3>Create secure profile</h3>
                  <p>Contact data is encrypted before storage.</p>
                  <label>
                    Profile label
                    <input
                      name="display_name"
                      defaultValue={profileId ? "" : "Primary profile"}
                      required
                      maxLength={200}
                    />
                  </label>
                  <label>
                    Full name
                    <input
                      name="full_name"
                      placeholder="Your name"
                      required
                      maxLength={200}
                    />
                  </label>
                  <label>
                    Email
                    <input
                      name="email"
                      type="email"
                      placeholder="you@example.com"
                      required
                      maxLength={320}
                    />
                  </label>
                  <button
                    className="button button--primary form-submit"
                    disabled={busy || status.state !== "ready"}
                    type="submit"
                  >
                    <ShieldCheck size={16} /> Create encrypted profile
                  </button>
                  {profileId ? (
                    <button
                      disabled={busy}
                      type="button"
                      onClick={() => setShowProfileForm(false)}
                    >
                      Cancel new profile
                    </button>
                  ) : null}
                </form>
              )}
            </article>
          </section>

          <GreenhouseDiscoveryPanel
            backendReady={status.state === "ready"}
            profileId={profileId}
            onImported={async (workflow) => {
              setWorkflows((current) => [
                workflow,
                ...current.filter(
                  (item) => item.workflow_id !== workflow.workflow_id,
                ),
              ]);
              setSelectedId(workflow.workflow_id);
              await refreshWorkflows();
            }}
          />

          <JobReadinessPanel
            key={`${selected?.application_id ?? "none"}:${selected?.profile_id ?? "none"}`}
            backendReady={status.state === "ready"}
            applicationId={selected?.application_id ?? null}
            profileId={selected?.profile_id ?? null}
            onChanged={refreshWorkflows}
            onPortalStarted={async (run) => {
              setSupervisedPortalRuns((current) => [
                run,
                ...current.filter((item) => item.id !== run.id),
              ]);
              await refreshWorkflows();
            }}
          />

          <section
            className="panel knowledge-panel"
            id="candidate-evidence"
            tabIndex={-1}
          >
            <div className="panel__header">
              <div>
                <h2>Candidate documents & evidence</h2>
                <p>
                  {knowledge
                    ? `${knowledge.documents.length} encrypted document variants · ${knowledge.claims.length} evidence-backed claims`
                    : "Create or select a candidate profile to begin"}
                </p>
              </div>
              <Upload size={19} />
            </div>
            <form
              action={(form) => void importResume(form)}
              className="workbench-form document-import-form"
            >
              <label>
                Variant label
                <input
                  name="variant_label"
                  defaultValue="General"
                  maxLength={120}
                  required
                />
              </label>
              <label>
                Job-family tags
                <input
                  name="job_family_tags"
                  placeholder="platform, cloud, security"
                  maxLength={1000}
                />
              </label>
              <label className="checkbox-row">
                <input name="is_primary" type="checkbox" />
                Prefer as the primary resume
              </label>
              <button
                className="button button--secondary form-submit"
                disabled={busy || !profileId}
                type="submit"
              >
                <Upload size={15} /> Choose & import resume
              </button>
            </form>
            <div className="knowledge-grid">
              <div className="document-variants">
                <strong>Resume variants</strong>
                {knowledge?.documents.some(
                  (document) =>
                    document.kind === "RESUME" && !document.archived,
                ) ? (
                  knowledge.documents
                    .filter(
                      (document) =>
                        document.kind === "RESUME" && !document.archived,
                    )
                    .map((document) => (
                      <div className="knowledge-row" key={document.id}>
                        <FileText size={15} />
                        <span>
                          <b>{document.display_name}</b>
                          <small>{document.variant_label}</small>
                        </span>
                        {document.is_primary ? <em>Primary</em> : null}
                      </div>
                    ))
                ) : (
                  <div className="empty-state empty-state--compact">
                    No candidate documents imported.
                  </div>
                )}
              </div>
              <div className="claim-review">
                <strong>Manual fact review</strong>
                {knowledge?.claims.some(
                  (claim) => claim.verification_status === "PROPOSED",
                ) ? (
                  knowledge.claims
                    .filter((claim) => claim.verification_status === "PROPOSED")
                    .slice(0, 6)
                    .map((claim) => (
                      <div className="claim-row" key={claim.id}>
                        <span>
                          <b>{claim.canonical_key}</b>
                          <small>{claim.statement}</small>
                        </span>
                        <button
                          aria-label={`Approve ${claim.canonical_key}`}
                          disabled={busy}
                          onClick={() => void reviewClaim(claim.id, true)}
                          type="button"
                        >
                          <Check size={13} />
                        </button>
                        <button
                          aria-label={`Reject ${claim.canonical_key}`}
                          disabled={busy}
                          onClick={() => void reviewClaim(claim.id, false)}
                          type="button"
                        >
                          <X size={13} />
                        </button>
                      </div>
                    ))
                ) : (
                  <div className="empty-state empty-state--compact">
                    No proposed facts are waiting for review.
                  </div>
                )}
              </div>
            </div>
            <div className="panel__header panel__header--subsection">
              <div>
                <h3>Governed answer library</h3>
                <p>
                  Review reusable application answers, link verified evidence,
                  and retain every correction as encrypted revision history
                </p>
              </div>
              <ShieldCheck size={18} />
            </div>
            <div className="answer-library">
              <form
                action={(form) => void createAnswer(form)}
                className="workbench-form answer-library__form"
              >
                <label>
                  Application question
                  <textarea name="question" maxLength={2000} required />
                </label>
                <label>
                  Canonical field
                  <input
                    name="canonical_field"
                    placeholder="work.authorization"
                    maxLength={160}
                    required
                  />
                </label>
                <label>
                  Reviewed answer
                  <textarea name="answer" maxLength={20000} required />
                </label>
                <div className="answer-library__evidence">
                  <strong>Verified evidence (optional)</strong>
                  {knowledge?.claims.filter(
                    (claim) =>
                      claim.verification_status === "VERIFIED" && claim.locked,
                  ).length ? (
                    knowledge.claims
                      .filter(
                        (claim) =>
                          claim.verification_status === "VERIFIED" &&
                          claim.locked,
                      )
                      .slice(0, 12)
                      .map((claim) => (
                        <label className="checkbox-row" key={claim.id}>
                          <input
                            name="evidence_claim_ids"
                            type="checkbox"
                            value={claim.id}
                          />
                          {claim.canonical_key}
                        </label>
                      ))
                  ) : (
                    <small>No locked verified claims are available yet.</small>
                  )}
                </div>
                <label>
                  Confidence
                  <input
                    name="confidence"
                    type="number"
                    min="0"
                    max="1"
                    step="0.05"
                    defaultValue="1"
                    required
                  />
                </label>
                <label>
                  Reuse permission
                  <select name="reuse_permission" defaultValue="APPLICATIONS">
                    <option value="APPLICATIONS">Applications</option>
                    <option value="PROFILE_ONLY">Profile only</option>
                    <option value="ANY">Any approved use</option>
                  </select>
                </label>
                <label className="checkbox-row">
                  <input name="approved" type="checkbox" defaultChecked />
                  Approved for reuse
                </label>
                <label className="checkbox-row">
                  <input name="locked" type="checkbox" defaultChecked />
                  Lock this reviewed answer
                </label>
                <button
                  className="button button--primary form-submit"
                  disabled={busy || !profileId}
                  type="submit"
                >
                  <Check size={15} /> Review & save answer
                </button>
              </form>
              <div className="answer-library__entries">
                {knowledge?.answers.length ? (
                  knowledge.answers.map((answer) => (
                    <details className="answer-entry" key={answer.id}>
                      <summary>
                        <span>
                          <b>{answer.canonical_field}</b>
                          <small>{answer.question}</small>
                        </span>
                        <em>Revision {answer.revision}</em>
                      </summary>
                      <form
                        action={(form) =>
                          void updateAnswer(answer.id, answer.revision, form)
                        }
                        className="workbench-form answer-library__form"
                      >
                        <label>
                          Application question
                          <textarea
                            name="question"
                            defaultValue={answer.question}
                            maxLength={2000}
                            required
                          />
                        </label>
                        <label>
                          Canonical field
                          <input
                            name="canonical_field"
                            defaultValue={answer.canonical_field}
                            maxLength={160}
                            required
                          />
                        </label>
                        <label>
                          Reviewed answer
                          <textarea
                            name="answer"
                            defaultValue={answer.answer}
                            maxLength={20000}
                            required
                          />
                        </label>
                        <div className="answer-library__evidence">
                          <strong>Verified evidence</strong>
                          {knowledge.claims
                            .filter(
                              (claim) =>
                                claim.verification_status === "VERIFIED" &&
                                claim.locked,
                            )
                            .slice(0, 12)
                            .map((claim) => (
                              <label className="checkbox-row" key={claim.id}>
                                <input
                                  name="evidence_claim_ids"
                                  type="checkbox"
                                  value={claim.id}
                                  defaultChecked={answer.evidence_claim_ids.includes(
                                    claim.id,
                                  )}
                                />
                                {claim.canonical_key}
                              </label>
                            ))}
                        </div>
                        <label>
                          Confidence
                          <input
                            name="confidence"
                            type="number"
                            min="0"
                            max="1"
                            step="0.05"
                            defaultValue={answer.confidence}
                            required
                          />
                        </label>
                        <label>
                          Reuse permission
                          <select
                            name="reuse_permission"
                            defaultValue={answer.reuse_permission}
                          >
                            <option value="APPLICATIONS">Applications</option>
                            <option value="PROFILE_ONLY">Profile only</option>
                            <option value="ANY">Any approved use</option>
                          </select>
                        </label>
                        <label className="checkbox-row">
                          <input
                            name="approved"
                            type="checkbox"
                            defaultChecked={answer.approved}
                          />
                          Approved for reuse
                        </label>
                        <label className="checkbox-row">
                          <input
                            name="locked"
                            type="checkbox"
                            defaultChecked={answer.locked}
                          />
                          Locked
                        </label>
                        <button
                          className="button button--primary form-submit"
                          disabled={busy}
                          type="submit"
                        >
                          Save reviewed correction
                        </button>
                      </form>
                      <button
                        className="button button--ghost"
                        disabled={busy}
                        onClick={() => void toggleAnswerHistory(answer.id)}
                        type="button"
                      >
                        {answerHistory[answer.id]
                          ? "Hide revision history"
                          : "View revision history"}
                      </button>
                      {answerHistory[answer.id]?.map((revision) => (
                        <div className="answer-revision" key={revision.id}>
                          <b>Revision {revision.revision}</b>
                          <span>{revision.answer}</span>
                          <small>
                            {new Date(revision.created_at).toLocaleString()}
                          </small>
                        </div>
                      ))}
                    </details>
                  ))
                ) : (
                  <div className="empty-state">
                    No reviewed reusable answers have been saved.
                  </div>
                )}
              </div>
            </div>
            <div className="panel__header panel__header--subsection">
              <div>
                <h3>Application answer review</h3>
                <p>
                  Log each question, prefer approved reuse, optionally request
                  an evidence-bound AI draft, then review before promotion
                </p>
              </div>
              <Bot size={18} />
            </div>
            <div className="answer-library">
              <form
                action={(form) => void draftApplicationAnswer(form)}
                className="workbench-form answer-library__form"
              >
                <label>
                  Target application
                  <select
                    disabled={busy}
                    name="application_id"
                    onChange={(event) => {
                      const workflow = workflows.find(
                        (item) =>
                          item.application_id === event.currentTarget.value,
                      );
                      if (workflow) setSelectedId(workflow.workflow_id);
                    }}
                    required
                    value={selected?.application_id ?? ""}
                  >
                    <option value="">Choose application</option>
                    {workflows
                      .filter(
                        (workflow) =>
                          workflow.profile_id === selected?.profile_id,
                      )
                      .map((workflow) => (
                        <option
                          key={workflow.application_id}
                          value={workflow.application_id}
                        >
                          {workflow.title} at {workflow.employer}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Portal question
                  <textarea name="question" maxLength={2000} required />
                </label>
                <label>
                  Canonical field
                  <input
                    name="canonical_field"
                    placeholder="experience.platform"
                    maxLength={160}
                    required
                  />
                </label>
                <label>
                  Answer kind
                  <select name="answer_kind" defaultValue="SHORT_TEXT">
                    <option value="EXACT">Exact value</option>
                    <option value="SHORT_TEXT">Short text</option>
                    <option value="LONG_TEXT">Long text</option>
                    <option value="NUMBER">Number</option>
                    <option value="DATE">Date</option>
                    <option value="YES_NO">Yes / No</option>
                    <option value="MULTIPLE_CHOICE">Multiple choice</option>
                    <option value="SALARY">Salary</option>
                    <option value="AVAILABILITY">Availability date</option>
                    <option value="TECHNOLOGY_EXPERIENCE">
                      Technology experience
                    </option>
                    <option value="BEHAVIORAL">Behavioral response</option>
                    <option value="EMPLOYER_SPECIFIC">Employer specific</option>
                  </select>
                </label>
                <label>
                  Allowed choices (one per line; multiple choice only)
                  <textarea name="choices" maxLength={5000} />
                </label>
                <label>
                  Minimum number (number / salary only)
                  <input name="minimum_number" type="number" step="any" />
                </label>
                <label>
                  Maximum number (number / salary only)
                  <input name="maximum_number" type="number" step="any" />
                </label>
                <label>
                  Earliest date (date / availability only)
                  <input name="earliest_date" type="date" />
                </label>
                <label>
                  Latest date (date / availability only)
                  <input name="latest_date" type="date" />
                </label>
                <label>
                  Character limit
                  <input
                    name="character_limit"
                    type="number"
                    min="1"
                    max="20000"
                    defaultValue="2000"
                    required
                  />
                </label>
                <label>
                  Reuse permission
                  <select name="reuse_permission" defaultValue="APPLICATIONS">
                    <option value="APPLICATIONS">Applications</option>
                    <option value="PROFILE_ONLY">Profile only</option>
                    <option value="ANY">Any approved use</option>
                  </select>
                </label>
                <label className="checkbox-row">
                  <input name="allow_ai" type="checkbox" />
                  Request governed AI only if no library answer matches
                </label>
                <label className="checkbox-row">
                  <input name="external_ai_consent" type="checkbox" />
                  Permit configured external AI for this draft
                </label>
                <button
                  className="button button--secondary form-submit"
                  disabled={busy || !profileId}
                  type="submit"
                >
                  <Sparkles size={15} /> Log & prepare draft
                </button>
              </form>
              <div className="answer-library__entries">
                {applicationAnswers.length ? (
                  applicationAnswers.map((answer) => (
                    <details className="answer-entry" key={answer.id} open>
                      <summary>
                        <span>
                          <b>{answer.canonical_field}</b>
                          <small>{answer.question}</small>
                        </span>
                        <em>{answer.status.replaceAll("_", " ")}</em>
                      </summary>
                      <div className="answer-revision">
                        <b>
                          {answer.source_type.replaceAll("_", " ")} · Revision{" "}
                          {answer.revision}
                        </b>
                        <span>
                          {answer.answer_kind.replaceAll("_", " ")} · Confidence{" "}
                          {Math.round(answer.confidence * 100)}% · Limit{" "}
                          {answer.character_limit}
                        </span>
                        {answer.model_id ? (
                          <small>
                            {answer.provider_id}/{answer.model_id} · Prompt{" "}
                            {answer.prompt_version}
                          </small>
                        ) : null}
                        {answer.limitations.map((limitation) => (
                          <small key={limitation}>{limitation}</small>
                        ))}
                      </div>
                      <form
                        action={(form) =>
                          void reviewApplicationAnswer(
                            answer.id,
                            answer.revision,
                            form,
                          )
                        }
                        className="workbench-form answer-library__form"
                      >
                        <label>
                          Reviewed application answer
                          <textarea
                            name="answer"
                            defaultValue={answer.answer ?? ""}
                            maxLength={answer.character_limit}
                            required
                          />
                        </label>
                        <div className="answer-library__evidence">
                          <strong>Verified evidence</strong>
                          {knowledge?.claims
                            .filter(
                              (claim) =>
                                claim.verification_status === "VERIFIED" &&
                                claim.locked,
                            )
                            .slice(0, 12)
                            .map((claim) => (
                              <label className="checkbox-row" key={claim.id}>
                                <input
                                  name="evidence_claim_ids"
                                  type="checkbox"
                                  value={claim.id}
                                  defaultChecked={answer.evidence_claim_ids.includes(
                                    claim.id,
                                  )}
                                />
                                {claim.canonical_key}
                              </label>
                            ))}
                        </div>
                        <label>
                          Confidence
                          <input
                            name="confidence"
                            type="number"
                            min="0"
                            max="1"
                            step="0.05"
                            defaultValue={answer.confidence || 1}
                            required
                          />
                        </label>
                        <label>
                          Future reuse permission
                          <select
                            name="reuse_permission"
                            defaultValue={answer.reuse_permission}
                          >
                            <option value="APPLICATIONS">Applications</option>
                            <option value="PROFILE_ONLY">Profile only</option>
                            <option value="ANY">Any approved use</option>
                          </select>
                        </label>
                        <button
                          className="button button--primary form-submit"
                          disabled={busy || answer.status === "PROMOTED"}
                          type="submit"
                        >
                          Save reviewed answer
                        </button>
                      </form>
                      {answer.status === "REVIEWED" ? (
                        <button
                          className="button button--secondary"
                          disabled={busy}
                          onClick={() =>
                            void promoteApplicationAnswer(
                              answer.id,
                              answer.revision,
                            )
                          }
                          type="button"
                        >
                          Promote to reusable library
                        </button>
                      ) : null}
                    </details>
                  ))
                ) : (
                  <div className="empty-state">
                    Choose an application to inspect its logged questions.
                  </div>
                )}
              </div>
            </div>
            <div
              className="panel__header panel__header--subsection"
              id="observed-field-binding"
            >
              <div>
                <h3>Observed portal field binding</h3>
                <p>
                  Compare a reviewed answer with the exact control, options,
                  limits, fingerprint, and automation permission before any fill
                </p>
              </div>
              <ShieldCheck size={18} />
            </div>
            <div className="answer-library">
              <form
                action={(form) => void previewApplicationFieldBinding(form)}
                className="workbench-form answer-library__form"
              >
                <label>
                  Reviewed application answer
                  <select name="application_answer_id" required>
                    <option value="">Choose reviewed answer</option>
                    {applicationAnswers
                      .filter((answer) =>
                        ["REVIEWED", "PROMOTED"].includes(answer.status),
                      )
                      .map((answer) => (
                        <option key={answer.id} value={answer.id}>
                          {answer.canonical_field} · revision {answer.revision}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Detected control from current supervised page
                  <select
                    aria-label="Detected control from current supervised page"
                    name="detected_control_key"
                    onChange={(event) =>
                      setDetectedControlKey(event.currentTarget.value)
                    }
                    value={detectedControlKey}
                  >
                    <option value="">Enter sanitized metadata manually</option>
                    {(latestSupervisedRun?.observed_controls ?? [])
                      .filter(
                        (control) =>
                          !["BUTTON", "LINK"].includes(control.kind) &&
                          control.visible &&
                          !control.disabled &&
                          !control.read_only &&
                          !control.busy &&
                          !control.inert &&
                          !control.accessibility_hidden &&
                          (latestSupervisedRun?.portal !== "GREENHOUSE" ||
                            latestSupervisedRun.greenhouse_form?.controls.some(
                              (item) =>
                                item.control_key === control.control_key &&
                                item.action === "REVIEW_FIELD",
                            )),
                      )
                      .map((control) => (
                        <option
                          key={control.control_key}
                          value={control.control_key}
                        >
                          {control.label ||
                            control.group_label ||
                            control.field_name ||
                            control.kind}{" "}
                          ·{" "}
                          {control.kind === "CUSTOM" &&
                          latestSupervisedRun?.portal === "GREENHOUSE" &&
                          latestSupervisedRun.greenhouse_form?.controls.some(
                            (item) =>
                              item.control_key === control.control_key &&
                              item.action === "REVIEW_FIELD",
                          )
                            ? "single select widget"
                            : control.kind.replaceAll("_", " ")}
                          {control.required ? " · required" : ""}
                          {control.repeat_count > 1
                            ? ` / repeated ${Number(control.repeat_index ?? 0) + 1}/${control.repeat_count}`
                            : ""}
                          {control.conditional_region ? " / conditional" : ""}
                          {control.widget_searchable
                            ? " / searchable widget"
                            : ""}
                        </option>
                      ))}
                  </select>
                  <small>
                    Selecting a detected control uses its exact portal, page
                    fingerprint, deterministic key, options, and constraints.
                  </small>
                </label>
                <label>
                  Portal / ATS
                  <input
                    disabled={Boolean(detectedControlKey)}
                    name="portal"
                    maxLength={80}
                    required={!detectedControlKey}
                  />
                </label>
                <label>
                  Page fingerprint
                  <input
                    disabled={Boolean(detectedControlKey)}
                    name="page_fingerprint"
                    maxLength={200}
                    required={!detectedControlKey}
                  />
                </label>
                <label>
                  Stable control key
                  <input
                    disabled={Boolean(detectedControlKey)}
                    name="control_key"
                    maxLength={200}
                    required={!detectedControlKey}
                  />
                </label>
                <label>
                  Control label
                  <input
                    disabled={Boolean(detectedControlKey)}
                    name="label"
                    maxLength={500}
                    required={!detectedControlKey}
                  />
                </label>
                <label>
                  Control kind
                  <select
                    disabled={Boolean(detectedControlKey)}
                    name="control_kind"
                    defaultValue="TEXT"
                  >
                    <option value="TEXT">Text</option>
                    <option value="TEXT_AREA">Text area</option>
                    <option value="EMAIL">Email</option>
                    <option value="TELEPHONE">Telephone</option>
                    <option value="NUMBER">Number</option>
                    <option value="DATE">Date</option>
                    <option value="SELECT">Select</option>
                    <option value="RADIO_GROUP">Radio group</option>
                    <option value="CHECKBOX">Checkbox</option>
                    <option value="FILE_UPLOAD">File upload</option>
                    <option value="SIGNATURE">Signature</option>
                    <option value="DISCLOSURE">Disclosure</option>
                    <option value="CUSTOM">Custom widget</option>
                  </select>
                </label>
                <label>
                  Observed options (one per line)
                  <textarea
                    disabled={Boolean(detectedControlKey)}
                    name="options"
                    maxLength={5000}
                  />
                </label>
                <label>
                  Character limit
                  <input
                    disabled={Boolean(detectedControlKey)}
                    name="character_limit"
                    type="number"
                    min="1"
                    max="20000"
                  />
                </label>
                <label>
                  Minimum number
                  <input
                    disabled={Boolean(detectedControlKey)}
                    name="minimum_number"
                    type="number"
                    step="any"
                  />
                </label>
                <label>
                  Maximum number
                  <input
                    disabled={Boolean(detectedControlKey)}
                    name="maximum_number"
                    type="number"
                    step="any"
                  />
                </label>
                <label>
                  Earliest date
                  <input
                    disabled={Boolean(detectedControlKey)}
                    name="earliest_date"
                    type="date"
                  />
                </label>
                <label>
                  Latest date
                  <input
                    disabled={Boolean(detectedControlKey)}
                    name="latest_date"
                    type="date"
                  />
                </label>
                <label className="checkbox-row">
                  <input
                    disabled={Boolean(detectedControlKey)}
                    name="required"
                    type="checkbox"
                  />{" "}
                  Required control
                </label>
                <label className="checkbox-row">
                  <input
                    disabled={Boolean(detectedControlKey)}
                    name="legal_attestation"
                    type="checkbox"
                  />{" "}
                  Legal attestation or signature
                </label>
                <button
                  className="button button--secondary form-submit"
                  disabled={busy || !answerApplicationId}
                  type="submit"
                >
                  Preview exact binding
                </button>
              </form>
              <div className="answer-library__entries">
                {latestSupervisedRun && answerApplicationId ? (
                  <button
                    className="button button--secondary"
                    disabled={
                      busy ||
                      latestSupervisedRun.workflow_id !== selected?.workflow_id
                    }
                    onClick={() => void reviewApplicationFieldCoverage()}
                    type="button"
                  >
                    <ListChecks size={14} /> Review required-field coverage
                  </button>
                ) : null}
                {fieldCoverage ? (
                  <article className="answer-entry field-binding-preview">
                    <strong>
                      {fieldCoverage.required_control_count} required controls
                    </strong>
                    <span>
                      {fieldCoverage.already_verified_count} verified ·{" "}
                      {fieldCoverage.satisfied_on_page_count} valid on page ·{" "}
                      {fieldCoverage.ready_to_execute_count} ready ·{" "}
                      {fieldCoverage.manual_required_count} manual ·{" "}
                      {fieldCoverage.unbound_count} unbound ·{" "}
                      {fieldCoverage.stale_binding_count} stale ·{" "}
                      {fieldCoverage.ambiguous_binding_count} ambiguous
                    </span>
                    {fieldCoverage.items.map((item) => (
                      <small key={item.control_key}>
                        {item.label} · {item.status.replaceAll("_", " ")} ·{" "}
                        {item.reason}
                      </small>
                    ))}
                    <small>
                      Review {fieldCoverage.review_fingerprint.slice(0, 16)}… ·
                      metadata only; no answer text decrypted
                    </small>
                  </article>
                ) : null}
                {fieldBindingPreview ? (
                  <article className="answer-entry field-binding-preview">
                    <strong>{fieldBindingPreview.preview.label}</strong>
                    <span>
                      {fieldBindingPreview.preview.control_kind.replaceAll(
                        "_",
                        " ",
                      )}{" "}
                      ·{" "}
                      {Math.round(fieldBindingPreview.preview.confidence * 100)}
                      % match ·{" "}
                      {fieldBindingPreview.preview.proposed_permission.replaceAll(
                        "_",
                        " ",
                      )}
                    </span>
                    {fieldBindingPreview.preview.validation_errors.map(
                      (message) => (
                        <small key={message}>{message}</small>
                      ),
                    )}
                    <button
                      className="button button--primary"
                      disabled={busy || !fieldBindingPreview.preview.compatible}
                      onClick={() => void approveApplicationFieldBinding()}
                      type="button"
                    >
                      Approve reviewed binding
                    </button>
                  </article>
                ) : null}
                {fieldBindings.map((binding) => (
                  <article
                    className="answer-entry field-binding-preview"
                    key={binding.id}
                  >
                    <strong>{binding.label}</strong>
                    <span>
                      {binding.canonical_field} ·{" "}
                      {binding.control_kind.replaceAll("_", " ")}
                    </span>
                    <small>
                      {binding.portal} ·{" "}
                      {binding.automation_permission.replaceAll("_", " ")} ·
                      answer revision {binding.answer_revision}
                    </small>
                    {binding.automation_permission === "AUTOFILL_ALLOWED" &&
                    latestSupervisedRun?.state === "AWAITING_USER" &&
                    latestSupervisedRun.workflow_id === selected?.workflow_id &&
                    latestSupervisedRun.page_fingerprint ===
                      binding.page_fingerprint &&
                    latestSupervisedRun.observed_controls.some(
                      (control) => control.control_key === binding.control_key,
                    ) &&
                    (latestSupervisedRun.portal !== "GREENHOUSE" ||
                      latestSupervisedRun.greenhouse_form?.controls.some(
                        (control) =>
                          control.control_key === binding.control_key &&
                          control.action === "REVIEW_FIELD",
                      )) ? (
                      <button
                        className="button button--primary"
                        disabled={busy}
                        onClick={() => void executeApplicationField(binding)}
                        type="button"
                      >
                        <ShieldCheck size={14} /> Review & populate exact field
                      </button>
                    ) : null}
                  </article>
                ))}
                {fieldExecutions.map((execution) => (
                  <article className="answer-entry" key={execution.id}>
                    <strong>
                      {execution.verified
                        ? "Verified field execution"
                        : "Unverified field execution"}
                    </strong>
                    <span>
                      {execution.portal} · {execution.action_kind} · answer
                      revision {execution.answer_revision}
                    </span>
                    <small>
                      Audit {execution.action_fingerprint.slice(0, 16)}… · no
                      answer text retained
                    </small>
                  </article>
                ))}
                {!fieldBindingPreview && !fieldBindings.length ? (
                  <div className="empty-state">
                    No reviewed portal controls are bound for this application.
                  </div>
                ) : null}
              </div>
            </div>
            <div className="panel__header panel__header--subsection">
              <div>
                <h3>Explainable resume selection</h3>
                <p>
                  Rank immutable variants against the job, requirements, tags,
                  and your primary preference; selection always requires review
                </p>
                <p>
                  For imported Greenhouse jobs, use Reviewed job readiness above
                  to review requirements and eligibility before selecting a
                  resume.
                </p>
              </div>
              <ListChecks size={18} />
            </div>
            <div className="portal-grid">
              <form
                action={(form) => void previewDocumentSelection(form)}
                className="workbench-form"
              >
                <label>
                  Target application
                  <select
                    disabled={busy}
                    name="application_id"
                    onChange={(event) => {
                      const workflow = workflows.find(
                        (item) =>
                          item.application_id === event.currentTarget.value,
                      );
                      if (workflow) setSelectedId(workflow.workflow_id);
                    }}
                    required
                    value={selected?.application_id ?? ""}
                  >
                    <option value="">Choose application</option>
                    {workflows
                      .filter(
                        (workflow) =>
                          workflow.profile_id === selected?.profile_id,
                      )
                      .map((workflow) => (
                        <option
                          key={workflow.application_id}
                          value={workflow.application_id}
                        >
                          {workflow.title} at {workflow.employer}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Preferred tags
                  <input
                    name="preferred_tags"
                    placeholder="platform, Kubernetes, fintech"
                    maxLength={1000}
                  />
                </label>
                <label className="checkbox-row">
                  <input name="prefer_primary" type="checkbox" defaultChecked />
                  Use primary-resume preference as one ranking factor
                </label>
                <button
                  className="button button--secondary form-submit"
                  disabled={
                    busy ||
                    !knowledge?.documents.length ||
                    !workflows.some(
                      (workflow) => workflow.profile_id === profileId,
                    )
                  }
                  type="submit"
                >
                  <Search size={16} /> Rank resume variants
                </button>
              </form>
              <div className="portal-status selection-results">
                {documentSelection ? (
                  <>
                    <span className="status-pill status-pill--safe">
                      Review required
                    </span>
                    <strong>
                      {documentSelection.preview.title} at{" "}
                      {documentSelection.preview.employer}
                    </strong>
                    {documentSelection.preview.recommendations.map(
                      (recommendation, index) => {
                        const selected =
                          recommendation.document_version_id ===
                          documentSelection.preview.current_document_version_id;
                        return (
                          <div
                            className="selection-result"
                            key={recommendation.document_version_id}
                          >
                            <span>
                              <b>
                                {index + 1}. {recommendation.variant_label}
                              </b>
                              <em>{Math.round(recommendation.score * 100)}%</em>
                            </span>
                            <small>{recommendation.display_name}</small>
                            <ul>
                              {recommendation.reasons.map((reason) => (
                                <li key={reason}>{reason}</li>
                              ))}
                            </ul>
                            <button
                              className="button button--primary"
                              disabled={busy || selected}
                              onClick={() =>
                                void approveDocumentSelection(
                                  recommendation.document_version_id,
                                )
                              }
                              type="button"
                            >
                              <ShieldCheck size={15} />
                              {selected
                                ? "Currently selected"
                                : "Review & select"}
                            </button>
                          </div>
                        );
                      },
                    )}
                  </>
                ) : (
                  <div className="empty-state empty-state--compact">
                    Rankings explain every score. Approval is bound to the exact
                    job, requirements, document versions, and ranking criteria.
                  </div>
                )}
              </div>
            </div>
            <div className="panel__header panel__header--subsection">
              <div>
                <h3>Tailored document review</h3>
                <p>
                  Generate from locked application-approved claims only; missing
                  required qualifications remain visible
                </p>
              </div>
              <FileText size={18} />
            </div>
            <div className="portal-grid">
              <form
                action={(form) => void previewTailoredDocument(form)}
                className="workbench-form"
              >
                <label>
                  Target application
                  <select
                    disabled={busy}
                    name="application_id"
                    onChange={(event) => {
                      const workflow = workflows.find(
                        (item) =>
                          item.application_id === event.currentTarget.value,
                      );
                      if (workflow) setSelectedId(workflow.workflow_id);
                    }}
                    required
                    value={selected?.application_id ?? ""}
                  >
                    <option value="">Choose application</option>
                    {workflows
                      .filter(
                        (workflow) =>
                          workflow.profile_id === selected?.profile_id,
                      )
                      .map((workflow) => (
                        <option
                          key={workflow.application_id}
                          value={workflow.application_id}
                        >
                          {workflow.title} at {workflow.employer}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Document kind
                  <select name="kind" defaultValue="RESUME">
                    <option value="RESUME">Resume</option>
                    <option value="COVER_LETTER">Cover letter</option>
                  </select>
                </label>
                <label>
                  Output
                  <select name="output_format" defaultValue="DOCX">
                    <option value="DOCX">DOCX</option>
                    <option value="PDF">PDF</option>
                  </select>
                </label>
                <label>
                  Variant label
                  <input
                    name="variant_label"
                    defaultValue="Tailored evidence"
                    maxLength={120}
                    required
                  />
                </label>
                <label>
                  Template
                  <select name="template" defaultValue="PROFESSIONAL">
                    <option value="PROFESSIONAL">Professional</option>
                    <option value="COMPACT">Compact</option>
                  </select>
                </label>
                <label>
                  Evidence ranking
                  <select name="ranking_mode" defaultValue="DETERMINISTIC">
                    <option value="DETERMINISTIC">Deterministic local</option>
                    <option value="GOVERNED_AI">
                      Governed AI with safe fallback
                    </option>
                  </select>
                </label>
                <label className="checkbox-row">
                  <input name="external_ai_consent" type="checkbox" />
                  Allow external AI processing for this preview
                </label>
                <button
                  className="button button--secondary form-submit"
                  disabled={
                    busy ||
                    !knowledge?.claims.some(
                      (claim) =>
                        claim.locked &&
                        claim.verification_status === "VERIFIED" &&
                        ["APPLICATIONS", "ANY"].includes(claim.permitted_use),
                    ) ||
                    !workflows.some(
                      (workflow) => workflow.profile_id === profileId,
                    )
                  }
                  type="submit"
                >
                  <Search size={16} /> Preview evidence
                </button>
              </form>
              <div className="portal-status">
                {tailoredDocument ? (
                  <>
                    <span className="status-pill status-pill--safe">
                      Review required
                    </span>
                    <strong>
                      {tailoredDocument.preview.title} at{" "}
                      {tailoredDocument.preview.employer}
                    </strong>
                    <p>
                      {tailoredDocument.preview.selected_claim_ids.length}{" "}
                      locked claims ·{" "}
                      {tailoredDocument.preview.matched_requirement_ids.length}{" "}
                      matched requirements
                    </p>
                    <small>
                      Template: {tailoredDocument.preview.template} · Ranking:{" "}
                      {tailoredDocument.preview.ranking_method}
                    </small>
                    {tailoredDocument.preview.ranking_notice ? (
                      <small>{tailoredDocument.preview.ranking_notice}</small>
                    ) : null}
                    {tailoredDocument.preview.missing_required_requirements
                      .length ? (
                      <small>
                        Missing required:{" "}
                        {tailoredDocument.preview.missing_required_requirements.join(
                          "; ",
                        )}
                      </small>
                    ) : (
                      <small>
                        No missing requirements are reported by this document
                        preview. Requirements may be absent or unreviewed;
                        eligibility is not established.
                      </small>
                    )}
                    <small>
                      For imported Greenhouse jobs, use Reviewed job readiness
                      to review qualification against the saved source.
                    </small>
                    <div aria-label="Exact generated document preview">
                      {tailoredDocument.preview.sections.map(
                        (section, sectionIndex) => (
                          <div key={`${section.heading}-${sectionIndex}`}>
                            <b>{section.heading}</b>
                            <ul>
                              {section.paragraphs.map((paragraph, index) => (
                                <li key={`${sectionIndex}-${index}`}>
                                  {paragraph}
                                </li>
                              ))}
                            </ul>
                          </div>
                        ),
                      )}
                    </div>
                    <button
                      className="button button--primary"
                      disabled={busy}
                      onClick={() => void generateTailoredDocument()}
                      type="button"
                    >
                      <ShieldCheck size={16} /> Review & generate exact document
                    </button>
                  </>
                ) : (
                  <div className="empty-state empty-state--compact">
                    Preview recomputes the job requirements and evidence
                    fingerprint. Generation requires a separate native approval.
                  </div>
                )}
              </div>
            </div>
          </section>

          <section
            className="panel portal-panel"
            id="application-portal"
            tabIndex={-1}
          >
            <div className="panel__header">
              <div>
                <h2>Reference ATS vertical slice</h2>
                <p>
                  Loopback fixtures only · production portal submission remains
                  locked
                </p>
              </div>
              <ShieldCheck size={19} />
            </div>
            <div className="portal-grid">
              <form
                action={(form) => void prepareReferencePortal(form)}
                className="workbench-form"
              >
                <label>
                  Fixture origin
                  <input
                    name="portal_origin"
                    defaultValue="http://127.0.0.1:4173"
                    required
                    type="url"
                  />
                </label>
                <label>
                  Job query
                  <input
                    name="query"
                    defaultValue="Python automation"
                    required
                    maxLength={200}
                  />
                </label>
                <button
                  className="button button--primary form-submit"
                  disabled={busy || !profileId || !knowledge?.documents.length}
                  type="submit"
                >
                  <Play size={16} /> Prepare verified application
                </button>
              </form>
              <div className="portal-status">
                {latestPortalRun ? (
                  <>
                    <span className="status-pill status-pill--safe">
                      {stateLabels[latestPortalRun.state] ??
                        latestPortalRun.state}
                    </span>
                    <strong>
                      Fit{" "}
                      {Math.round(latestPortalRun.qualification.score * 100)}%
                    </strong>
                    <p>
                      {latestPortalRun.field_mappings.length} canonical fields ·{" "}
                      {latestPortalRun.deduplicated
                        ? "existing job reused"
                        : "new job recorded"}
                    </p>
                    {latestPortalRun.submission_evidence ? (
                      <small>
                        Confirmation{" "}
                        {latestPortalRun.submission_evidence.confirmation_code}
                      </small>
                    ) : null}
                    {latestPortalRun.state === "READY_TO_SUBMIT" ? (
                      <button
                        className="button button--primary"
                        disabled={busy}
                        onClick={() =>
                          void confirmReferencePortal(latestPortalRun)
                        }
                        type="button"
                      >
                        <ShieldCheck size={16} /> Confirm fixture submission
                      </button>
                    ) : null}
                  </>
                ) : (
                  <div className="empty-state empty-state--compact">
                    Import and approve a resume, then provide a running
                    reference ATS fixture origin.
                  </div>
                )}
              </div>
            </div>
            <div className="panel__header panel__header--subsection">
              <div>
                <h3 id="supervised-posting-review" tabIndex={-1}>
                  Supervised live portal session
                </h3>
                <p>
                  Visible browser, exact-origin allowlist, manual challenges,
                  and fingerprint-bound final confirmation
                </p>
              </div>
              <UserRound size={18} />
            </div>
            <div className="portal-grid">
              <form
                action={(form) => void startSupervisedPortal(form)}
                className="workbench-form"
              >
                <label>
                  Portal
                  <select name="portal" defaultValue="LINKEDIN" required>
                    {portalCatalog
                      .filter(
                        (adapter) =>
                          !["REFERENCE_ATS", "GREENHOUSE"].includes(
                            adapter.kind,
                          ),
                      )
                      .map((adapter) => (
                        <option key={adapter.kind} value={adapter.kind}>
                          {adapter.display_name}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Exact HTTPS start URL
                  <input
                    name="start_url"
                    placeholder="https://www.linkedin.com/jobs/view/..."
                    required
                    type="url"
                  />
                </label>
                <label>
                  Persistent browser profile
                  <input
                    name="profile_name"
                    list="saved-portal-profile-names"
                    placeholder="workday-tenant-a"
                    pattern="[A-Za-z0-9_-]+"
                    required
                    maxLength={80}
                  />
                  <datalist id="saved-portal-profile-names">
                    {savedPortalProfiles
                      .filter(
                        (profile) =>
                          profile.engine === "msedge" &&
                          profile.portal !== "GREENHOUSE" &&
                          profile.reusable,
                      )
                      .map((profile) => (
                        <option
                          key={`${profile.engine}:${profile.profileName}`}
                          label={`${profile.portal.replaceAll("_", " ")} · ${profile.allowedOrigins.join(", ")}`}
                          value={profile.profileName}
                        />
                      ))}
                  </datalist>
                  <small>
                    Reuse a saved name only for its same portal and exact origin
                    set. Use a new name for another tenant or account.
                  </small>
                </label>
                <label>
                  Additional exact origins (optional)
                  <textarea
                    name="allowed_origins"
                    placeholder="https://tenant.example.com"
                    rows={2}
                  />
                </label>
                <button
                  className="button button--primary form-submit"
                  disabled={busy || !selected}
                  type="submit"
                >
                  <Play size={16} /> Start supervised browser
                </button>
                <small>
                  Sign in directly in the visible browser. The persistent
                  profile may retain browser cookies; Job Apply Pro never stores
                  or auto-fills the portal password or security code.
                </small>
              </form>
              <div className="portal-status">
                {latestSupervisedRun ? (
                  <>
                    <span className="status-pill status-pill--safe">
                      {latestSupervisedRun.state.replaceAll("_", " ")}
                    </span>
                    <strong>
                      {latestSupervisedRun.portal.replaceAll("_", " ")}
                    </strong>
                    <p>
                      {latestSupervisedRun.current_match?.page_type ??
                        "Unrecognized page"}{" "}
                      · {latestSupervisedRun.evidence.length} captured steps
                    </p>
                    <small title={latestSupervisedRun.current_url}>
                      {latestSupervisedRun.current_url}
                    </small>
                    {latestSupervisedRun.intervention_reasons.length ? (
                      <small>
                        Manual:{" "}
                        {latestSupervisedRun.intervention_reasons.join(", ")}
                      </small>
                    ) : null}
                    {latestSupervisedRun.portal === "LINKEDIN" &&
                    latestSupervisedRun.current_match?.page_type ===
                      "JOB_DETAIL" ? (
                      <article className="answer-entry field-binding-preview">
                        <strong>Reviewed LinkedIn job identity</strong>
                        {linkedInJobIdentity?.run_id ===
                          latestSupervisedRun.id &&
                        linkedInJobIdentity.page_fingerprint ===
                          latestSupervisedRun.page_fingerprint ? (
                          <>
                            <span>{linkedInJobIdentity.title}</span>
                            <small>
                              Job {linkedInJobIdentity.external_id} ·{" "}
                              {linkedInJobIdentity.source_url}
                            </small>
                            <small>
                              Review{" "}
                              {linkedInJobIdentity.review_fingerprint.slice(
                                0,
                                16,
                              )}
                              … · read-only; nothing imported or sent
                            </small>
                          </>
                        ) : (
                          <small>
                            Review the exact captured URL, page fingerprint, and
                            single visible H1. This reads no credentials and
                            performs no LinkedIn action or job import.
                          </small>
                        )}
                        <button
                          className="button button--secondary"
                          disabled={busy}
                          onClick={() =>
                            void reviewLinkedInJobIdentity(latestSupervisedRun)
                          }
                          type="button"
                        >
                          <Search size={14} /> Review job identity
                        </button>
                        <button
                          className="button button--secondary"
                          disabled={busy}
                          onClick={() =>
                            void reviewLinkedInJobPosting(latestSupervisedRun)
                          }
                          type="button"
                        >
                          <Search size={14} /> Review job posting
                        </button>
                        {linkedInJobPosting?.run_id ===
                          latestSupervisedRun.id &&
                        linkedInJobPosting.browser_session_id ===
                          latestSupervisedRun.browser_session_id &&
                        linkedInJobPosting.source_url ===
                          latestSupervisedRun.current_url &&
                        linkedInJobPosting.page_fingerprint ===
                          latestSupervisedRun.page_fingerprint ? (
                          <section aria-label="Reviewed LinkedIn job posting">
                            <strong>{linkedInJobPosting.title}</strong>
                            <p>{linkedInJobPosting.employer}</p>
                            {linkedInJobPosting.location ? (
                              <p>{linkedInJobPosting.location}</p>
                            ) : null}
                            <p style={{ whiteSpace: "pre-wrap" }}>
                              {linkedInJobPosting.description}
                            </p>
                            <small>{linkedInJobPosting.notice}</small>
                            {selected &&
                            selected.workflow_id ===
                              latestSupervisedRun.workflow_id ? (
                              <LinkedInSavePanel
                                review={linkedInJobPosting}
                                run={latestSupervisedRun}
                                workflow={selected}
                                disabled={busy || status.state !== "ready"}
                                onImported={(workflow) => {
                                  setWorkflows((current) => [
                                    workflow,
                                    ...current.filter(
                                      (item) =>
                                        item.workflow_id !==
                                        workflow.workflow_id,
                                    ),
                                  ]);
                                  setSelectedId(workflow.workflow_id);
                                }}
                              />
                            ) : null}
                          </section>
                        ) : null}
                      </article>
                    ) : null}
                    {stepCaptureRequired.includes(latestSupervisedRun.id) ? (
                      <p role="status">
                        Capture the current step before another reviewed field,
                        upload or navigation action. Do not retry an uncertain
                        action.
                      </p>
                    ) : null}
                    {selected &&
                    selected.workflow_id === latestSupervisedRun.workflow_id ? (
                      <ApplicationPlanningPanel
                        run={latestSupervisedRun}
                        workflow={selected}
                        disabled={busy || status.state !== "ready"}
                        onImported={(workflow) => {
                          setWorkflows((current) => [
                            workflow,
                            ...current.filter(
                              (item) =>
                                item.workflow_id !== workflow.workflow_id,
                            ),
                          ]);
                          setSelectedId(workflow.workflow_id);
                        }}
                      />
                    ) : null}
                    {latestSupervisedRun.reviewed_links?.length ? (
                      <article className="answer-entry field-binding-preview">
                        <strong>Reviewed direct links</strong>
                        <small>
                          Each option navigates to the backend-derived exact URL
                          instead of clicking the page element. Links with query
                          strings, fragments, downloads, redirects, or another
                          portal are excluded or refused.
                        </small>
                        {latestSupervisedRun.reviewed_links.map((link) => (
                          <div
                            className="field-binding-preview"
                            key={link.control_key}
                          >
                            <small>
                              {link.label} · {link.target_origin}
                              {link.target_path}
                            </small>
                            <button
                              aria-label={`Review and navigate ${link.label}`}
                              className="button button--secondary"
                              disabled={busy}
                              onClick={() =>
                                void navigateSupervisedPortalLink(
                                  latestSupervisedRun,
                                  link.control_key,
                                )
                              }
                              type="button"
                            >
                              <ShieldCheck size={14} /> Review & navigate link
                            </button>
                          </div>
                        ))}
                      </article>
                    ) : null}
                    {latestSupervisedRun.greenhouse_form ? (
                      <article className="answer-entry field-binding-preview">
                        <strong>
                          Greenhouse{" "}
                          {latestSupervisedRun.greenhouse_form.stage
                            .replaceAll("_", " ")
                            .toLowerCase()}{" "}
                          form contract
                        </strong>
                        <span>
                          {
                            latestSupervisedRun.greenhouse_form
                              .satisfied_required_count
                          }
                          /
                          {
                            latestSupervisedRun.greenhouse_form
                              .required_control_count
                          }{" "}
                          required controls satisfied ·{" "}
                          {
                            latestSupervisedRun.greenhouse_form
                              .review_field_count
                          }{" "}
                          field reviews ·{" "}
                          {
                            latestSupervisedRun.greenhouse_form
                              .upload_review_count
                          }{" "}
                          upload reviews ·{" "}
                          {
                            latestSupervisedRun.greenhouse_form
                              .manual_intervention_count
                          }{" "}
                          manual
                        </span>
                        <small>
                          {latestSupervisedRun.greenhouse_form.ready_to_advance
                            ? `Ready for separately reviewed ${latestSupervisedRun.greenhouse_form.navigation_label ?? "navigation"}`
                            : "Not ready to advance; resolve every required blocking control."}
                        </small>
                        {latestSupervisedRun.greenhouse_form.controls.map(
                          (control) => (
                            <div
                              className="field-binding-preview"
                              key={control.control_key}
                            >
                              <small>
                                {control.label} ·{" "}
                                {control.action.replaceAll("_", " ")} ·
                                postcondition{" "}
                                {control.postcondition.replaceAll("_", " ")}
                                {control.blocking ? " · blocking" : ""}
                              </small>
                              {control.action === "REVIEW_FIELD" ? (
                                <button
                                  className="button button--secondary"
                                  disabled={busy}
                                  onClick={() =>
                                    reviewGreenhouseField(control.control_key)
                                  }
                                  type="button"
                                >
                                  <ShieldCheck size={14} /> Review field binding
                                </button>
                              ) : null}
                              {control.action === "REVIEW_DOCUMENT_UPLOAD" ? (
                                <button
                                  className="button button--secondary"
                                  disabled={busy}
                                  onClick={() =>
                                    void executeGreenhouseFormAction(
                                      latestSupervisedRun,
                                      "REVIEW_DOCUMENT_UPLOAD",
                                      control.control_key,
                                    )
                                  }
                                  type="button"
                                >
                                  <Upload size={14} /> Review & upload document
                                </button>
                              ) : null}
                              {control.action === "REVIEW_NAVIGATION" &&
                              latestSupervisedRun.greenhouse_form
                                ?.ready_to_advance ? (
                                <button
                                  className="button button--secondary"
                                  disabled={busy}
                                  onClick={() =>
                                    void executeGreenhouseFormAction(
                                      latestSupervisedRun,
                                      "REVIEW_NAVIGATION",
                                      control.control_key,
                                    )
                                  }
                                  type="button"
                                >
                                  <Play size={14} /> Review & advance form
                                </button>
                              ) : null}
                              {control.action === "USER_INTERVENTION" ? (
                                <small>
                                  Manual handoff: complete this control only in
                                  the visible supervised browser, then capture
                                  the page again. The app will not infer or
                                  automate this value.
                                </small>
                              ) : null}
                            </div>
                          ),
                        )}
                        <small>
                          Contract review{" "}
                          {latestSupervisedRun.greenhouse_form.review_fingerprint.slice(
                            0,
                            16,
                          )}
                          … · sanitized replay support is not live compatibility
                        </small>
                      </article>
                    ) : null}
                    {!["STOPPED", "SUBMISSION_CONFIRMED"].includes(
                      latestSupervisedRun.state,
                    ) ? (
                      <div className="button-row">
                        <button
                          className="button button--secondary"
                          disabled={busy}
                          onClick={() =>
                            void captureSupervisedPortal(latestSupervisedRun)
                          }
                          type="button"
                        >
                          <RefreshCw size={14} /> Capture current step
                        </button>
                        {latestSupervisedRun.state === "READY_TO_SUBMIT" &&
                        (latestSupervisedRun.portal !== "GREENHOUSE" ||
                          latestSupervisedRun.greenhouse_form?.controls.filter(
                            (control) =>
                              control.action === "FINAL_SUBMISSION_GATE",
                          ).length === 1) ? (
                          <button
                            className="button button--primary"
                            disabled={busy}
                            onClick={() =>
                              void submitSupervisedPortal(latestSupervisedRun)
                            }
                            type="button"
                          >
                            <ShieldCheck size={14} /> Review & submit exact page
                          </button>
                        ) : null}
                        <button
                          className="button button--secondary"
                          disabled={busy}
                          onClick={() =>
                            void stopSupervisedPortal(latestSupervisedRun)
                          }
                          type="button"
                        >
                          <CircleStop size={14} /> Stop & preserve trace
                        </button>
                      </div>
                    ) : null}
                  </>
                ) : (
                  <div className="empty-state empty-state--compact">
                    Disabled by default. Enable browser automation, supervised
                    execution, and an explicit portal allowlist in local
                    configuration before starting.
                  </div>
                )}
              </div>
            </div>
            {savedPortalProfiles.length ? (
              <>
                {profileLifecycleMessage ? (
                  <p className="inline-status">{profileLifecycleMessage}</p>
                ) : null}
                <div
                  className="adapter-health"
                  aria-label="Saved supervised portal profiles"
                  role="region"
                >
                  {savedPortalProfiles.map((profile) => (
                    <div
                      className="adapter-health__item"
                      key={`${profile.engine}:${profile.profileName.toLowerCase()}`}
                    >
                      <div>
                        <strong>{profile.profileName}</strong>
                        <small>
                          {profile.portal.replaceAll("_", " ")} ·{" "}
                          {profile.engine}
                        </small>
                      </div>
                      <span
                        className={`status-pill ${profile.reusable ? "status-pill--safe" : "status-pill--warning"}`}
                      >
                        {profile.lifecycleState === "AVAILABLE"
                          ? "Origin bound"
                          : profile.lifecycleState === "ACTIVE"
                            ? "Active"
                            : profile.lifecycleState === "CLEANUP_PENDING"
                              ? "Cleanup pending"
                              : profile.lifecycleState === "RETIRED"
                                ? "Retired"
                                : "New name required"}
                      </span>
                      <small>{profile.allowedOrigins.join(", ")}</small>
                      {profile.lifecycleState === "AVAILABLE" ? (
                        <button
                          className="button button--danger"
                          disabled={busy}
                          onClick={() =>
                            void retirePortalProfile(
                              profile.engine,
                              profile.profileName,
                            )
                          }
                          type="button"
                        >
                          Retire local profile data
                        </button>
                      ) : null}
                      {profile.lifecycleState === "CLEANUP_PENDING" &&
                      profile.pendingCleanupId ? (
                        <button
                          className="button button--danger"
                          disabled={busy}
                          onClick={() =>
                            void cleanupPortalProfile(
                              profile.engine,
                              profile.profileName,
                              profile.pendingCleanupId!,
                            )
                          }
                          type="button"
                        >
                          Finish isolated profile cleanup
                        </button>
                      ) : null}
                    </div>
                  ))}
                </div>
              </>
            ) : null}
            <div
              className="adapter-health"
              aria-label="Portal adapter health"
              role="region"
            >
              {portalCatalog.map((adapter) => (
                <div className="adapter-health__item" key={adapter.kind}>
                  <div>
                    <strong>{adapter.display_name}</strong>
                    <small>{adapter.strategy.replaceAll("_", " ")}</small>
                  </div>
                  <span className="status-pill status-pill--safe">
                    {adapter.support_status.replaceAll("_", " ")}
                  </span>
                  <small>
                    {adapter.replay_validated_page_types.length} replay page
                    types · {adapter.live_validated_page_types.length} live ·
                    production off
                  </small>
                </div>
              ))}
            </div>
          </section>

          <section className="panel challenge-panel" id="challenge-framework">
            <div className="panel__header">
              <div>
                <h2>Challenge framework</h2>
                <p>
                  CAPTCHA intervention, questionnaires, and timed assessments
                </p>
              </div>
              <ListChecks size={19} />
            </div>
            <div className="challenge-workspace">
              <div className="challenge-summary">
                {activeChallenge ? (
                  <>
                    <span className="status-pill status-pill--safe">
                      {activeChallenge.detection.kind} ·{" "}
                      {activeChallenge.status}
                    </span>
                    <strong>
                      {activeChallenge.questions.length} detected questions
                    </strong>
                    <p>
                      {activeChallenge.remaining_seconds == null
                        ? "No visible timer"
                        : `${activeChallenge.remaining_seconds}s remaining`}
                    </p>
                    {activeChallenge.status === "INTERVENTION_REQUIRED" ? (
                      <button
                        className="button button--primary"
                        disabled={busy}
                        onClick={() => void finishChallenge(activeChallenge)}
                        type="button"
                      >
                        <ShieldCheck size={16} /> I completed the CAPTCHA
                      </button>
                    ) : null}
                    {activeChallenge.status === "REVIEW_REQUIRED" ? (
                      <button
                        className="button button--primary"
                        disabled={busy}
                        onClick={() => void finishChallenge(activeChallenge)}
                        type="button"
                      >
                        <ShieldCheck size={16} /> Confirm challenge completion
                      </button>
                    ) : null}
                  </>
                ) : (
                  <>
                    <p>
                      Inspect the selected workflow’s active browser page and
                      create a durable challenge checkpoint.
                    </p>
                    <button
                      className="button button--primary"
                      disabled={busy || !selected}
                      onClick={() => void detectChallenge()}
                      type="button"
                    >
                      <Search size={16} /> Detect challenge
                    </button>
                  </>
                )}
              </div>
              <div className="challenge-questions">
                {activeChallenge?.questions.map((question) => {
                  const answer = activeChallenge.answers.find(
                    (item) => item.question_id === question.id,
                  );
                  const suggestion = challengeSuggestions.find(
                    (item) => item.question_id === question.id,
                  );
                  return (
                    <form
                      action={(form) =>
                        void answerChallenge(activeChallenge.id, form)
                      }
                      className="challenge-question"
                      key={question.id}
                    >
                      <input
                        name="question_id"
                        type="hidden"
                        value={question.id}
                      />
                      <label>
                        {question.prompt}
                        {question.required ? " *" : ""}
                        {question.options.length ? (
                          <select
                            defaultValue={
                              answer?.value ?? suggestion?.value ?? ""
                            }
                            disabled={
                              busy ||
                              question.legal_attestation ||
                              question.signature_required
                            }
                            name="value"
                          >
                            <option value="">Choose an answer</option>
                            {question.options.filter(Boolean).map((option) => (
                              <option key={option} value={option}>
                                {option}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <input
                            defaultValue={
                              answer?.value ?? suggestion?.value ?? ""
                            }
                            disabled={
                              busy ||
                              question.legal_attestation ||
                              question.signature_required
                            }
                            maxLength={question.character_limit ?? undefined}
                            name="value"
                          />
                        )}
                      </label>
                      {question.legal_attestation ||
                      question.signature_required ? (
                        <small>
                          Direct user action is required for this field.
                        </small>
                      ) : (
                        <button
                          className="button button--secondary"
                          disabled={busy}
                          type="submit"
                        >
                          <Check size={14} /> Verify answer
                        </button>
                      )}
                    </form>
                  );
                }) ?? (
                  <div className="empty-state empty-state--compact">
                    Challenge questions and verified answers will appear here.
                  </div>
                )}
              </div>
            </div>
          </section>

          <section className="panel operations-panel" id="operations-recovery">
            <div className="panel__header">
              <div>
                <h2>Operations, recovery & licensing</h2>
                <p>
                  Audit-reconciled reports, model cost, encrypted backups, and
                  recovery-safe entitlement status
                </p>
              </div>
              <ShieldCheck size={19} />
            </div>
            <div className="operations-grid">
              <article className="operations-card">
                <span>Confirmed / attempted</span>
                <strong>
                  {operations?.applications.submission_confirmed ?? 0} /{" "}
                  {operations?.applications.submission_attempted ?? 0}
                </strong>
                <small>
                  Attempts never count as independently confirmed submissions.
                </small>
              </article>
              <article className="operations-card">
                <span>Interviews / offers</span>
                <strong>
                  {operations?.applications.interviews_received ?? 0} /{" "}
                  {operations?.applications.offers_received ?? 0}
                </strong>
                <small>Derived from correlated encrypted communications.</small>
              </article>
              <article className="operations-card">
                <span>Model cost</span>
                <strong>
                  $
                  {((operations?.models.cost_micros ?? 0) / 1_000_000).toFixed(
                    4,
                  )}
                </strong>
                <small>
                  {operations?.models.input_tokens ?? 0} input ·{" "}
                  {operations?.models.output_tokens ?? 0} output tokens
                </small>
              </article>
              <article className="operations-card">
                <span>License</span>
                <strong>{operations?.license.status ?? "LOADING"}</strong>
                <small>
                  Recovery allowed:{" "}
                  {operations?.license.recovery_allowed ? "yes" : "no"}
                </small>
              </article>
              <article className="operations-card">
                <span>Secure updates</span>
                <strong>{updateStatus?.state ?? "LOADING"}</strong>
                <small>
                  {updateStatus?.message ?? "Reading update status…"}
                </small>
              </article>
            </div>
            <div className="external-effects-workspace">
              <div className="external-effects-workspace__header">
                <div>
                  <strong>External effects requiring attention</strong>
                  <p>
                    Automatic retry and automatic clearing are disabled. Review
                    the provider or browser outcome before deliberately starting
                    a new action.
                  </p>
                </div>
                <span
                  className={`status-pill ${
                    (operations?.external_effects.unresolved ?? 0) === 0
                      ? "status-pill--safe"
                      : "status-pill--warning"
                  }`}
                >
                  {operations?.external_effects.unresolved ?? 0} unresolved
                </span>
              </div>
              {reconciliationMessage && (
                <p className="status-note" role="status">
                  {reconciliationMessage}
                </p>
              )}
              {operations?.unresolved_external_effects.length ? (
                <div className="external-effect-list">
                  {operations.unresolved_external_effects.map((effect) => (
                    <article key={effect.id}>
                      <div>
                        <span>{effect.kind.replaceAll("_", " ")}</span>
                        <strong>{effect.status}</strong>
                      </div>
                      <small>
                        {effect.subject_type} · {effect.subject_id} ·{" "}
                        {effect.attempt_count} attempt
                        {effect.attempt_count === 1 ? "" : "s"}
                      </small>
                      {effect.error_code && (
                        <small>Safe code: {effect.error_code}</small>
                      )}
                      <small>
                        {effect.status === "PREPARED"
                          ? "No dispatch was recorded. Preserve the claim and inspect local evidence before any new action."
                          : effect.status === "DISPATCHING"
                            ? "Dispatch began without a terminal result. Do not retry while the outcome is unknown."
                            : "The provider or browser outcome must be reconciled, or handed to the user, before a new action."}
                      </small>
                      <time dateTime={effect.updated_at}>
                        Updated {new Date(effect.updated_at).toLocaleString()}
                      </time>
                      {effect.reconciliation_available &&
                        effect.kind === "BROWSER_ACTION" &&
                        effect.subject_type === "browser_session" &&
                        (effect.reconciliation_kind ===
                          "BROWSER_FIELD_VALUE_CONFIRMED" ||
                          effect.reconciliation_kind ===
                            "BROWSER_NAVIGATION_CONFIRMED" ||
                          effect.reconciliation_kind ===
                            "BROWSER_UPLOAD_CONFIRMED" ||
                          effect.reconciliation_kind ===
                            "BROWSER_SUBMISSION_CONFIRMED") &&
                        browserSessions.some(
                          (session) => session.id === effect.subject_id,
                        ) && (
                          <button
                            className="button button--secondary"
                            disabled={busy}
                            onClick={() =>
                              void (effect.reconciliation_kind ===
                              "BROWSER_NAVIGATION_CONFIRMED"
                                ? reconcileBrowserNavigation(
                                    effect.id,
                                    effect.subject_id,
                                  )
                                : effect.reconciliation_kind ===
                                    "BROWSER_SUBMISSION_CONFIRMED"
                                  ? reconcileBrowserSubmission(
                                      effect.id,
                                      effect.subject_id,
                                    )
                                  : effect.reconciliation_kind ===
                                      "BROWSER_UPLOAD_CONFIRMED"
                                    ? reconcileBrowserUpload(
                                        effect.id,
                                        effect.subject_id,
                                      )
                                    : reconcileBrowserField(
                                        effect.id,
                                        effect.subject_id,
                                      ))
                            }
                            type="button"
                          >
                            <ShieldCheck size={15} />
                            {effect.reconciliation_kind ===
                            "BROWSER_NAVIGATION_CONFIRMED"
                              ? "Verify navigation outcome"
                              : effect.reconciliation_kind ===
                                  "BROWSER_SUBMISSION_CONFIRMED"
                                ? "Verify confirmed submission"
                                : effect.reconciliation_kind ===
                                    "BROWSER_UPLOAD_CONFIRMED"
                                  ? "Verify current upload outcome"
                                  : "Verify current field outcome"}
                          </button>
                        )}
                    </article>
                  ))}
                </div>
              ) : (
                <div className="empty-state empty-state--compact">
                  No unresolved external effects require attention.
                </div>
              )}
            </div>
            <MediaCleanupPanel backendReady={status.state === "ready"} />
            <div className="backup-workspace">
              <div>
                <strong>Encrypted local backups</strong>
                <p>
                  Outer-encrypted archives include a versioned manifest and
                  per-entry SHA-256 integrity hashes.
                </p>
                <div className="hero-actions">
                  <button
                    className="button button--primary"
                    disabled={busy}
                    onClick={() => void createEncryptedBackup()}
                    type="button"
                  >
                    <ShieldCheck size={15} /> Create verified backup
                  </button>
                  <button
                    className="button button--secondary"
                    disabled={busy || backups.length === 0}
                    onClick={() =>
                      backups[0] && void verifyEncryptedBackup(backups[0].id)
                    }
                    type="button"
                  >
                    <Check size={15} /> Verify latest
                  </button>
                  <button
                    className="button button--secondary"
                    disabled={busy || backups.length === 0}
                    onClick={() =>
                      backups[0] && void stageLatestRestore(backups[0].id)
                    }
                    type="button"
                  >
                    <RotateCcw size={15} /> Stage restore
                  </button>
                  {restorePlan?.status === "STAGED" && (
                    <button
                      className="button button--danger"
                      disabled={busy}
                      onClick={() => void applyStagedRestore(restorePlan)}
                      type="button"
                    >
                      <ShieldCheck size={15} /> Apply staged restore
                    </button>
                  )}
                  <button
                    className="button button--secondary"
                    disabled={busy || backupSchedules.length > 0}
                    onClick={() => void createDailyBackupSchedule()}
                    type="button"
                  >
                    <CalendarDays size={15} /> Schedule daily
                  </button>
                  <button
                    className="button button--secondary"
                    disabled={busy}
                    onClick={() => void exportDiagnostics()}
                    type="button"
                  >
                    <FileText size={15} /> Export diagnostics
                  </button>
                  <button
                    className="button button--secondary"
                    disabled={busy || updateStatus?.state === "DISABLED"}
                    onClick={() => void checkForUpdates()}
                    type="button"
                  >
                    <RefreshCw size={15} /> Check for updates
                  </button>
                  {updateStatus?.state === "AVAILABLE" && (
                    <button
                      className="button button--secondary"
                      disabled={busy}
                      onClick={() => void downloadUpdate()}
                      type="button"
                    >
                      <Upload size={15} /> Download update
                    </button>
                  )}
                  {updateStatus?.state === "DOWNLOADED" && (
                    <button
                      className="button button--primary"
                      disabled={busy}
                      onClick={() =>
                        void window.jobApplyPro.workbench.installUpdate()
                      }
                      type="button"
                    >
                      <RotateCcw size={15} /> Restart and install
                    </button>
                  )}
                </div>
              </div>
              <div className="backup-status">
                {backups[0] ? (
                  <>
                    <span className="status-pill status-pill--safe">
                      {backups[0].status}
                    </span>
                    <strong>{backups[0].label}</strong>
                    <small>
                      {backups[0].entries.length} entries ·{" "}
                      {(backups[0].archive_size_bytes / 1024).toFixed(1)} KiB ·
                      schema {backups[0].schema_revision}
                    </small>
                    <small>
                      {backupSchedules[0]
                        ? `Next scheduled backup: ${new Date(
                            backupSchedules[0].next_run_at,
                          ).toLocaleString()}`
                        : "No automatic backup schedule is configured."}
                    </small>
                    {restorePlan && (
                      <small>
                        Restore {restorePlan.status.toLowerCase()}:{" "}
                        {restorePlan.file_count} files · fingerprint{" "}
                        {restorePlan.fingerprint.slice(0, 12)}…
                      </small>
                    )}
                    {diagnosticPath && (
                      <small>
                        Redacted diagnostics saved to {diagnosticPath}
                      </small>
                    )}
                  </>
                ) : (
                  <small>No local backup has been created yet.</small>
                )}
              </div>
            </div>
            <div className="operations-reports">
              <article>
                <strong>Application report</strong>
                <div className="operations-report-list">
                  {operations?.application_report.slice(0, 5).map((row) => (
                    <div key={row.workflow_id}>
                      <span>
                        {row.employer} · {row.title}
                      </span>
                      <small>
                        {row.state} · attempted{" "}
                        {row.submission_attempted ? "yes" : "no"} · confirmed{" "}
                        {row.submission_confirmed ? "yes" : "no"}
                      </small>
                    </div>
                  )) ?? null}
                  {operations?.application_report.length === 0 && (
                    <small>
                      No application evidence has been recorded yet.
                    </small>
                  )}
                </div>
              </article>
              <article>
                <strong>Interview and recruiter report</strong>
                <div className="operations-report-list">
                  {operations?.interview_report.slice(0, 5).map((row) => (
                    <div key={row.communication_id}>
                      <span>{row.subject}</span>
                      <small>
                        {row.category} · {row.sender} ·{" "}
                        {new Date(row.received_at).toLocaleDateString()}
                      </small>
                    </div>
                  )) ?? null}
                  {operations?.interview_report.length === 0 && (
                    <small>
                      No correlated recruiter activity has been recorded yet.
                    </small>
                  )}
                </div>
              </article>
            </div>
            <div className="help-grid">
              {helpTopics.slice(0, 4).map((topic) => (
                <article key={topic.id}>
                  <strong>{topic.title}</strong>
                  <small>{topic.summary}</small>
                </article>
              ))}
            </div>
          </section>

          <section
            className="panel communications-panel"
            id="communication-scheduling"
            tabIndex={-1}
          >
            <div className="panel__header">
              <div>
                <h2>Communication & scheduling</h2>
                <p>
                  Encrypted message correlation, review-only replies, provider
                  health, and audited calendar changes
                </p>
              </div>
              <div className="provider-configuration-actions">
                <span className="status-pill status-pill--safe">
                  {providerConfiguration?.source.replaceAll("_", " ") ??
                    "LOADING CONFIGURATION"}
                </span>
                <button
                  className="button button--secondary"
                  disabled={
                    busy || providerConfiguration?.source === "ENVIRONMENT"
                  }
                  onClick={() => void importProviderConfiguration()}
                  type="button"
                >
                  <Upload size={14} /> Import provider config
                </button>
                {providerConfiguration?.source === "ENCRYPTED_DATABASE" ? (
                  <button
                    className="button button--danger"
                    disabled={busy}
                    onClick={() => void clearProviderConfiguration()}
                    type="button"
                  >
                    Clear config
                  </button>
                ) : null}
                <Mail size={19} />
              </div>
            </div>
            <div className="provider-configuration-summary">
              <strong>Provider registration control</strong>
              <span>
                {providerConfiguration?.source === "ENVIRONMENT"
                  ? "Managed by the process environment; desktop replacement is disabled."
                  : providerConfiguration?.providers.length
                    ? `${providerConfiguration.providers.length} provider registration${providerConfiguration.providers.length === 1 ? "" : "s"} encrypted locally. ${providerConfiguration.automatic_categories.length ? `${providerConfiguration.automatic_categories.length} automatic categor${providerConfiguration.automatic_categories.length === 1 ? "y is" : "ies are"} enabled.` : "Automatic sending is disabled."} Importing does not authorize accounts.`
                    : "No provider registration is active. Import a reviewed JSON configuration; passwords, tokens, and client secrets are rejected."}
              </span>
            </div>
            <div className="integration-grid">
              {integrationHealth.map((integration) => (
                <article
                  className="integration-card"
                  key={integration.provider}
                >
                  <div>
                    {integration.provider.includes("CALENDAR") ? (
                      <CalendarDays size={17} />
                    ) : (
                      <Mail size={17} />
                    )}
                    <strong>{integration.provider.replaceAll("_", " ")}</strong>
                  </div>
                  <span
                    className={`status-pill ${
                      integration.status === "CONNECTED"
                        ? "status-pill--safe"
                        : "status-pill--warning"
                    }`}
                  >
                    {integration.status.replaceAll("_", " ")}
                  </span>
                  <small>{integration.message}</small>
                  {integration.account_hint ? (
                    <small>{integration.account_hint}</small>
                  ) : null}
                  {integration.granted_scopes.length ? (
                    <small>
                      {integration.granted_scopes.length} reviewed OAuth scopes
                      · {integration.read_enabled ? "read" : "no read"} ·{" "}
                      {integration.write_enabled ? "write" : "no write"}
                    </small>
                  ) : null}
                  {integration.status === "AUTHORIZATION_REQUIRED" ? (
                    <button
                      className="button button--primary"
                      disabled={busy}
                      onClick={() =>
                        void startProviderAuthorization(integration.provider)
                      }
                      type="button"
                    >
                      Review & connect
                    </button>
                  ) : null}
                  {integration.status === "CONNECTED" ? (
                    <>
                      {!integration.provider.includes("CALENDAR") &&
                      integration.read_enabled ? (
                        <button
                          className="button button--primary"
                          disabled={busy}
                          onClick={() =>
                            void syncProviderMessages(integration.provider)
                          }
                          type="button"
                        >
                          Sync messages
                        </button>
                      ) : null}
                      {integration.provider.includes("CALENDAR") &&
                      integration.read_enabled ? (
                        <button
                          className="button button--primary"
                          disabled={busy}
                          onClick={() =>
                            void syncProviderCalendar(integration.provider)
                          }
                          type="button"
                        >
                          Sync calendar
                        </button>
                      ) : null}
                      <button
                        className="button button--danger"
                        disabled={busy}
                        onClick={() =>
                          void revokeProviderAuthorization(integration.provider)
                        }
                        type="button"
                      >
                        Revoke access
                      </button>
                    </>
                  ) : null}
                </article>
              ))}
            </div>
            {calendarWriteProviders.length ? (
              <CalendarEventPanel
                backendReady={status.state === "ready"}
                providers={calendarWriteProviders}
                workflows={workflows}
              />
            ) : null}
            {providerSyncMessage ? (
              <div className="provider-sync-status" role="status">
                <Check size={16} />
                <span>{providerSyncMessage}</span>
                <button
                  aria-label="Dismiss provider sync result"
                  onClick={() => setProviderSyncMessage(null)}
                  type="button"
                >
                  <X size={15} />
                </button>
              </div>
            ) : null}
            <div className="communication-list">
              {communications.length ? (
                communications.slice(0, 5).map((record) => (
                  <article key={record.id}>
                    <span>
                      {record.analysis.classification.category.replaceAll(
                        "_",
                        " ",
                      )}
                    </span>
                    <div>
                      <strong>{record.analysis.message.subject}</strong>
                      <small>
                        {record.analysis.correlation.workflow_id
                          ? `Matched ${record.analysis.correlation.workflow_id}`
                          : "Manual correlation review required"}
                      </small>
                    </div>
                    <time>
                      {new Date(record.received_at).toLocaleDateString()}
                    </time>
                  </article>
                ))
              ) : (
                <div className="empty-state empty-state--compact">
                  No provider messages have been imported. OAuth remains
                  disabled until credentials are configured in Settings.
                </div>
              )}
            </div>
            <MailDraftPanel
              backendReady={status.state === "ready"}
              records={communications}
              workflows={workflows}
            />
          </section>

          <RuntimeCapabilityPanel />
          <section className="panel timeline-panel">
            <div className="panel__header">
              <div>
                <h2>Persisted event timeline</h2>
                <p>
                  {selected
                    ? `${selected.employer} · ${selected.title}`
                    : "Select a workflow to inspect its evidence"}
                </p>
              </div>
              <Activity size={19} />
            </div>
            <div className="timeline-list">
              {selected?.events.length ? (
                [...selected.events].reverse().map((event) => (
                  <div className="timeline-event" key={event.id}>
                    <span className="timeline-event__sequence">
                      {event.sequence}
                    </span>
                    <div>
                      <strong>
                        {stateLabels[event.next_state] ?? event.next_state}
                      </strong>
                      <p>{event.cause}</p>
                    </div>
                    <time>
                      {new Date(event.occurred_at).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </time>
                  </div>
                ))
              ) : (
                <div className="empty-state empty-state--compact">
                  Workflow events will appear here.
                </div>
              )}
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
