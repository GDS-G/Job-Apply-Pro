import type {
  EmployerDestinationBinding,
  EmployerNativeEffect,
  EmployerNativeStepApproval,
} from "./employer-handoff.js";
import type {
  ApplicationFieldExecution,
  GreenhouseFormActionApproval,
  SupervisedPortalRunSnapshot,
} from "./index.js";

export interface ApplicationFieldExecutionApproval {
  binding_id: string;
  review_page_fingerprint: string;
  greenhouse_form_review_fingerprint?: string | null;
  confirmation_phrase: string;
}

export interface FullApplicationStepApproval {
  application_id: string;
  run_id: string;
  control_key: string;
  action: "REVIEW_FIELD" | "REVIEW_DOCUMENT_UPLOAD" | "REVIEW_NAVIGATION";
  review_page_fingerprint: string;
  plan_review_fingerprint: string;
  field_approval?: ApplicationFieldExecutionApproval | null;
  greenhouse_approval?: GreenhouseFormActionApproval | null;
  employer_approval?: EmployerNativeStepApproval | null;
}

export interface FullApplicationStepResult {
  application_id: string;
  run_id: string;
  control_key: string;
  action: "REVIEW_FIELD" | "REVIEW_DOCUMENT_UPLOAD" | "REVIEW_NAVIGATION";
  field_execution: ApplicationFieldExecution | null;
  run: SupervisedPortalRunSnapshot | null;
  native_execution?: EmployerNativeEffect | null;
  continuation_binding?: EmployerDestinationBinding | null;
  binding_review_required?: boolean;
  operation_verified: boolean;
  capture_required: true;
  notice: string;
}
