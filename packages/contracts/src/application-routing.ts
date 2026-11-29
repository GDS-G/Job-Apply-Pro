import type { GreenhouseFormContractAssessment, PortalKind } from "./index.js";

export interface ApplicationRoute {
  policy_version: "observed-application-route-v1";
  source_portal: PortalKind;
  target_portal: PortalKind;
  application_mode: "BOARD_HOSTED" | "FULL_APPLICATION";
  source_url: string;
  source_page_fingerprint: string;
  control_key: string;
  label: string;
  target_url: string;
  target_origin: string;
  requires_origin_approval: boolean;
  navigation_authorized: false;
  missing_requirements: string[];
  route_fingerprint: string;
}

export type FullApplicationAction =
  | "REVIEW_FIELD"
  | "REVIEW_DOCUMENT_UPLOAD"
  | "REVIEW_NAVIGATION"
  | "FINAL_SUBMISSION_GATE"
  | "USER_INTERVENTION"
  | "OBSERVE_ONLY";

export interface FullApplicationControl {
  control_key: string;
  label: string;
  required: boolean;
  action: FullApplicationAction;
  reason: string;
}

export interface FullApplicationAssessment {
  policy_version: "full-application-plan-v1";
  portal: PortalKind;
  page_type: string;
  page_fingerprint: string;
  origin: string;
  supported: boolean;
  controls: FullApplicationControl[];
  required_control_count: number;
  satisfied_required_count: number;
  ready_to_advance: boolean;
  navigation_control_key: string | null;
  final_submission_control_key: string | null;
  missing_requirements: string[];
  execution_authorized: false;
  greenhouse_form: GreenhouseFormContractAssessment | null;
  review_fingerprint: string;
}
