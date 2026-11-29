import type {
  ApplicationAuthorityContext,
  ApplicationAuthorityPreviewRequest,
  ApplicationAuthorityScope,
} from "./application-authority.js";

export type FinalSubmissionRequest = ApplicationAuthorityPreviewRequest;
export interface FinalSubmissionPreview {
  context: ApplicationAuthorityContext;
  request: FinalSubmissionRequest;
  identity: { employer: string; title: string; external_id: string };
  page_fingerprint: string;
  plan_fingerprint: string;
  control_key: string;
  control_label: string;
  locator: {
    strategy: string;
    value: string;
    name: string | null;
    exact: boolean;
  };
  document_name: string;
  summary_text: string;
  answers: {
    answer_id: string;
    revision: number;
    question: string;
    value: string;
  }[];
  checks: {
    kind: string;
    value: string | null;
    locator: FinalSubmissionPreview["locator"] | null;
  }[];
  summary_fingerprint: string;
  review_fingerprint: string;
  notice: string;
}
export interface FinalSubmissionApproval extends FinalSubmissionRequest {
  expected_review_fingerprint: string;
  confirmation_phrase: "SUBMIT THIS EXACT APPLICATION";
}
export interface FinalSubmissionResult {
  receipt_id: string;
  application_id: string;
  status: "DISPATCHING" | "UNCERTAIN" | "CONFIRMED";
  browser_action_id: string | null;
  notice: string;
}
export interface FinalSubmissionReviewInput extends ApplicationAuthorityScope {
  run_id: string;
  review_id: string;
}
export interface FinalSubmissionSubmitInput extends FinalSubmissionReviewInput {
  expected_review_fingerprint: string;
}
export interface FinalSubmissionReceiptInput extends ApplicationAuthorityScope {
  receipt_id: string;
}
