import type {
  EmployerHandoffAdmission,
  EmployerDestinationBinding,
  JobReadinessSnapshot,
  ReadinessSelectionReview,
  SupervisedPortalRunSnapshot,
  BrowserObservedControl,
} from "@job-apply-pro/contracts";
import { boardFixture, workflow as captureWorkflow } from "./board-import.js";
const board = boardFixture();
export const workflow = {
  ...captureWorkflow,
  application_id: "target-app",
  workflow_id: "target-workflow",
  title: "Engineer",
  employer: "Fixture Employer",
};
export const source = board.source;
export const admission: EmployerHandoffAdmission = {
  id: "13a25865-f812-4c6b-a186-6c3ea186b01e",
  context: {
    application_id: workflow.application_id,
    job_id: "job",
    profile_id: workflow.profile_id,
    workflow_id: workflow.workflow_id,
    source_workflow_id: board.run.workflow_id,
    source_run_id: board.run.id,
    source_session_id: board.run.browser_session_id,
    source_fingerprint: "a".repeat(64),
    readiness_fingerprint: "b".repeat(64),
    claims_fingerprint: "c".repeat(64),
    document_version_id: "resume-version",
    document_sha256: "d".repeat(64),
  },
  target: {
    reference: "r".repeat(43),
    origin: "https://careers.example.com",
    display_url: "https://careers.example.com/apply",
    fingerprint: "e".repeat(64),
    source_sequence: 1,
  },
  control_key: "apply",
  source_page_fingerprint: board.run.page_fingerprint,
  target_profile_name: "private_fixture",
  review_fingerprint: "f".repeat(64),
  state: "PREPARED",
  target_session_id: null,
  created_at: "2026-11-05T12:00:00Z",
  updated_at: "2026-11-05T12:00:00Z",
  expires_at: "2099-01-01T00:00:00Z",
};
export const sourceRun = {
  ...board.run,
  observed_controls: [
    {
      control_key: "apply",
      kind: "LINK",
      visible: true,
      disabled: false,
      accessibility_hidden: false,
      inert: false,
      label: "Apply",
      text: "Apply",
      observed_target: admission.target,
    } as BrowserObservedControl,
  ],
};
export const targetRun: SupervisedPortalRunSnapshot = {
  ...board.run,
  id: "12a25865-f812-4c6b-a186-6c3ea186b01e",
  workflow_id: workflow.workflow_id,
  browser_session_id: "14a25865-f812-4c6b-a186-6c3ea186b01e",
  portal: "GREENHOUSE",
  current_url: admission.target.display_url,
  allowed_origins: [admission.target.origin],
  page_fingerprint: "b".repeat(32),
  observed_controls: [],
};
export const launched = {
  ...admission,
  state: "LAUNCHED" as const,
  target_session_id: targetRun.browser_session_id,
};
export const ready: JobReadinessSnapshot = {
  application_id: workflow.application_id,
  job_id: "job",
  profile_id: workflow.profile_id,
  workflow_id: workflow.workflow_id,
  state: "APPLICATION_OPENED",
  supported: true,
  status: "READY",
  source,
  source_fingerprint: "a".repeat(64),
  spans: [],
  evidence_claims: [],
  requirements_review: null,
  qualification_review: null,
  selection_review: {
    document_version_id: "resume-version",
    revision: 1,
  } as ReadinessSelectionReview,
  allowed_actions: [],
  notice: "Synthetic ready source",
};
export const binding: EmployerDestinationBinding = {
  id: "15a25865-f812-4c6b-a186-6c3ea186b01e",
  revision: 1,
  status: "PREPARED",
  admission_id: admission.id,
  context: admission.context,
  run_id: targetRun.id,
  browser_session_id: targetRun.browser_session_id,
  destination_origin: admission.target.origin,
  destination_url_fingerprint: "0".repeat(64),
  destination_target_fingerprint: admission.target.fingerprint,
  identity: {
    evidence_kind: "EXPLICIT_REVIEW",
    employer: "Fixture Employer",
    title: "Engineer",
    job_identifier: "fixture42",
    evidence_fingerprint: "1".repeat(64),
  },
  account_context_fingerprint: "2".repeat(64),
  browser_context_id: "b".repeat(43),
  observation_sequence: 1,
  page_fingerprint: targetRun.page_fingerprint,
  review_fingerprint: "3".repeat(64),
  created_at: admission.created_at,
  updated_at: admission.updated_at,
};
export const state = {
  application_id: workflow.application_id,
  admissions: [launched],
  bindings: [],
  read_only: true as const,
};
export const openInput = {
  application_id: workflow.application_id,
  profile_id: workflow.profile_id,
  control_key: "apply",
};
export const bindInput = {
  application_id: workflow.application_id,
  profile_id: workflow.profile_id,
  admission_id: admission.id,
  run_id: targetRun.id,
  expected_page_fingerprint: targetRun.page_fingerprint,
  evidence_kind: binding.identity.evidence_kind,
  employer: binding.identity.employer,
  title: binding.identity.title,
  job_identifier: binding.identity.job_identifier,
};
