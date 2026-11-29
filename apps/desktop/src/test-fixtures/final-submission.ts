import type {
  FinalSubmissionPreview,
  FinalSubmissionResult,
} from "@job-apply-pro/contracts";
import { answer, context } from "./application-authority.js";
export function finalPreview(): FinalSubmissionPreview {
  return {
    context: structuredClone(context),
    request: {
      run_id: context.run_id,
      answer_ids: [answer.id],
      destination_binding_id: null,
      destination_binding_revision: null,
    },
    identity: {
      employer: "Fixture Employer",
      title: "Engineer",
      external_id: "job-123",
    },
    page_fingerprint: "a".repeat(32),
    plan_fingerprint: "b".repeat(64),
    control_key: "submit",
    control_label: "Submit application",
    locator: {
      strategy: "ROLE",
      value: "button",
      name: "Submit application",
      exact: true,
    },
    document_name: "reviewed-resume.pdf",
    summary_text: "First name: Sample. reviewed-resume.pdf",
    answers: [
      {
        answer_id: answer.id,
        revision: answer.revision,
        question: "First name",
        value: "Sample",
      },
    ],
    checks: [],
    summary_fingerprint: "c".repeat(64),
    review_fingerprint: "d".repeat(64),
    notice: "Inspect only",
  };
}
export const finalReceipt: FinalSubmissionResult = {
  receipt_id: "12345678-1234-4234-8234-123456789abc",
  application_id: context.application_id,
  status: "UNCERTAIN",
  browser_action_id: null,
  notice: "Submission is unproven. Do not retry.",
};
