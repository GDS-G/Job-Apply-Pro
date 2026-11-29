import type { FullApplicationStepApproval } from "./full-application-execution.js";
/** Selection only. Approval and document authority are derived in the native process. */
export interface EmployerNativeStepInput {
  request_id: string;
  application_id: string;
  profile_id: string;
  run_id: string;
  browser_session_id: string;
  binding_id: string;
  binding_revision: number;
  control_key: string;
  action: Exclude<FullApplicationStepApproval["action"], "REVIEW_FIELD">;
  review_page_fingerprint: string;
  plan_review_fingerprint: string;
}
