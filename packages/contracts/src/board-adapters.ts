import type { PortalKind } from "./index.js";

export type BoardStage =
  | "SEARCH"
  | "JOB_DETAIL"
  | "APPLICATION"
  | "DOCUMENTS"
  | "QUESTIONS"
  | "REVIEW"
  | "CONFIRMATION"
  | "INTERVENTION"
  | "UNSUPPORTED";

export type BoardDisposition =
  | "READ_ONLY"
  | "PLAN_AVAILABLE"
  | "HANDOFF_REQUIRED"
  | "USER_INTERVENTION"
  | "FINAL_SUBMISSION_GATE"
  | "CONFIRMATION_UNVERIFIED"
  | "UNSUPPORTED";

export type BoardApplicationMode =
  "QUICK_APPLY" | "FULL_APPLICATION" | "EMPLOYER_HANDOFF";

export interface BoardJobIdentity {
  portal: PortalKind;
  external_id: string;
  canonical_url: string;
}

export interface BoardLaunchRoute {
  control_key: string;
  label: string;
  mode: BoardApplicationMode;
  target_url: string | null;
  target_origin: string | null;
  requires_origin_review: boolean;
}

export interface BoardFormPlan {
  field_control_keys: string[];
  upload_control_keys: string[];
  intervention_control_keys: string[];
  unsatisfied_required_control_keys: string[];
  navigation_control_key: string | null;
  submission_control_key: string | null;
  ready_for_reviewed_navigation: boolean;
  submission_authorized: false;
}

export interface BoardJobPosting {
  external_id: string;
  employer: string;
  title: string;
  location: string | null;
  description: string;
  requirements: string[];
  source_url: string;
}

export interface BoardAdapterAssessment {
  policy_version: "board-observation-plan/1";
  portal: PortalKind;
  source_url: string;
  source_origin: string;
  page_fingerprint: string;
  stage: BoardStage;
  disposition: BoardDisposition;
  job: BoardJobIdentity | null;
  posting: BoardJobPosting | null;
  launch_routes: BoardLaunchRoute[];
  form: BoardFormPlan | null;
  reasons: string[];
  assessment_fingerprint: string;
  production_validated: false;
}

export interface SupervisedBoardAssessment {
  run_id: string;
  browser_session_id: string;
  assessment: BoardAdapterAssessment;
  captured_at: string;
  review_fingerprint: string;
  read_only: true;
}
