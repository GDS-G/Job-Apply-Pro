import type {
  ApplicationAnswer,
  ApplicationAuthorityApproveInput,
  ApplicationAuthorityContext,
  ApplicationAuthorization,
  BrowserSessionSnapshot,
} from "@job-apply-pro/contracts";
import { workflow, ready, targetRun } from "./employer-handoff.js";
export { workflow, ready, targetRun };
export const answer = {
  id: "approved-answer",
  application_id: workflow.application_id,
  profile_id: workflow.profile_id,
  job_id: ready.job_id,
  revision: 2,
  question: "First name",
  normalized_question: "first name",
  canonical_field: "first_name",
  answer: "Sample",
  status: "REVIEWED",
  reuse_permission: "APPLICATIONS",
} as ApplicationAnswer;
export const context: ApplicationAuthorityContext = {
  application_id: workflow.application_id,
  profile_id: workflow.profile_id,
  workflow_id: workflow.workflow_id,
  job_id: ready.job_id,
  run_id: targetRun.id,
  browser_session_id: targetRun.browser_session_id,
  portal: targetRun.portal,
  profile_name: "fixture_browser",
  engine: "chromium",
  origin: targetRun.allowed_origins[0]!,
  browser_context_id: "b".repeat(43),
  account_context_fingerprint: "2".repeat(64),
  current_url_fingerprint: "0".repeat(64),
  source_fingerprint: ready.source_fingerprint!,
  readiness_fingerprint: "a".repeat(64),
  evidence_fingerprint: "b".repeat(64),
  document_version_id: ready.selection_review!.document_version_id,
  document_sha256: "d".repeat(64),
  destination_binding_id: null,
  destination_binding_revision: null,
  answers: [
    {
      answer_id: answer.id,
      revision: answer.revision,
      canonical_field: answer.canonical_field,
      content_fingerprint: "e".repeat(64),
      question_fingerprint: "f".repeat(64),
    },
  ],
};
export function browserSession(): BrowserSessionSnapshot {
  return {
    id: context.browser_session_id,
    workflow_id: context.workflow_id,
    engine: context.engine,
    profile_name: context.profile_name,
    state: "ACTIVE",
    current_url: targetRun.current_url,
    allowed_origins: [context.origin],
    observation: {
      origin: context.origin,
      observed_at: new Date().toISOString(),
      authority_context: {
        browser_context_id: context.browser_context_id,
        account_context_fingerprint: context.account_context_fingerprint,
        current_url_fingerprint: context.current_url_fingerprint,
      },
    },
  } as BrowserSessionSnapshot;
}
export const input: ApplicationAuthorityApproveInput = {
  application_id: workflow.application_id,
  profile_id: workflow.profile_id,
  review_id: "d3a25865-f812-4c6b-a186-6c3ea186b01e",
  run_id: targetRun.id,
  answer_ids: [answer.id],
  destination_binding_id: null,
  destination_binding_revision: null,
  max_steps: 40,
  max_navigation_steps: 0,
  max_run_seconds: 600,
  expires_in_minutes: 60,
};
export function grant(fingerprint: string): ApplicationAuthorization {
  return {
    id: "application-grant",
    revision: 1,
    status: "ACTIVE",
    context: structuredClone(context),
    request: {
      expected_context_fingerprint: fingerprint,
      expires_at: new Date(Date.now() + 3600_000).toISOString(),
      max_steps: 40,
      max_navigation_steps: 0,
      max_run_seconds: 600,
      final_submission: "SEPARATE_REVIEW_REQUIRED",
      confirmation_phrase: "AUTHORIZE THIS APPLICATION",
    },
    issued_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  };
}
