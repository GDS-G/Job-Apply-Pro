import type {
  EmployerNativeStepInput,
  FullApplicationAssessment,
  FullApplicationStepApproval,
  FullApplicationStepResult,
} from "@job-apply-pro/contracts";
import { binding, state, targetRun, workflow } from "./employer-handoff.js";
export { ready, workflow, targetRun } from "./employer-handoff.js";
export const activeBinding = {
  ...binding,
  status: "ACTIVE" as const,
  revision: 2,
};
export const employerState = { ...state, bindings: [activeBinding] };
export const nativeInput: EmployerNativeStepInput = {
  request_id: "21a25865-f812-4c6b-a186-6c3ea186b01e",
  application_id: workflow.application_id,
  profile_id: workflow.profile_id,
  run_id: targetRun.id,
  browser_session_id: targetRun.browser_session_id,
  binding_id: activeBinding.id,
  binding_revision: activeBinding.revision,
  control_key: "resume",
  action: "REVIEW_DOCUMENT_UPLOAD",
  review_page_fingerprint: targetRun.page_fingerprint,
  plan_review_fingerprint: "a".repeat(64),
};
export const nativePlan: FullApplicationAssessment = {
  policy_version: "full-application-plan-v1",
  portal: targetRun.portal,
  page_type: "APPLICATION",
  page_fingerprint: targetRun.page_fingerprint,
  origin: activeBinding.destination_origin,
  supported: true,
  controls: [
    {
      control_key: "resume",
      label: "Resume",
      action: "REVIEW_DOCUMENT_UPLOAD",
      required: false,
      reason: "Native file input",
    },
    {
      control_key: "next",
      label: "Next",
      action: "REVIEW_NAVIGATION",
      required: false,
      reason: "Exact non-submit button",
    },
    {
      control_key: "submit",
      label: "Submit application",
      action: "FINAL_SUBMISSION_GATE",
      required: false,
      reason: "Separate gate",
    },
  ],
  required_control_count: 0,
  satisfied_required_count: 0,
  ready_to_advance: true,
  navigation_control_key: "next",
  final_submission_control_key: "submit",
  missing_requirements: [],
  execution_authorized: false,
  greenhouse_form: null,
  review_fingerprint: nativeInput.plan_review_fingerprint,
};
export function approval(input = nativeInput): FullApplicationStepApproval {
  return {
    application_id: input.application_id,
    run_id: input.run_id,
    control_key: input.control_key,
    action: input.action,
    review_page_fingerprint: input.review_page_fingerprint,
    plan_review_fingerprint: input.plan_review_fingerprint,
    employer_approval: {
      binding_id: input.binding_id,
      expected_binding_revision: input.binding_revision,
      ...(input.action === "REVIEW_DOCUMENT_UPLOAD"
        ? {
            document_version_id: activeBinding.context.document_version_id,
            document_sha256: activeBinding.context.document_sha256,
          }
        : {}),
      confirmation_phrase: "EXECUTE REVIEWED EMPLOYER STEP",
    },
  };
}
export function nativeResult(input = nativeInput): FullApplicationStepResult {
  const upload = input.action === "REVIEW_DOCUMENT_UPLOAD";
  return {
    application_id: input.application_id,
    run_id: input.run_id,
    control_key: input.control_key,
    action: input.action,
    field_execution: null,
    run: null,
    native_execution: {
      browser_action_id: "31a25865-f812-4c6b-a186-6c3ea186b01e",
      browser_session_id: input.browser_session_id,
      action_kind: upload ? "UPLOAD" : "CLICK",
      verification_kind: upload
        ? "FILE_INPUT_SHA256"
        : "APPLICATION_STAGE_ADVANCED",
      control_key: input.control_key,
      before_fingerprint: input.review_page_fingerprint,
      after_fingerprint: "c".repeat(32),
      verified: true,
      error: null,
    },
    continuation_binding: null,
    binding_review_required: !upload,
    operation_verified: true,
    capture_required: true,
    notice: "Local synthetic result",
  };
}
