import type {
  EmployerHandoffAdmission,
  EmployerIdentityReviewRequest,
  EmployerDestinationBinding,
} from "./employer-handoff.js";
import type { SupervisedPortalRunSnapshot } from "./index.js";
export interface EmployerOpenInput {
  application_id: string;
  profile_id: string;
  control_key: string;
}
export interface EmployerLaunchResult {
  admission: EmployerHandoffAdmission;
  run: SupervisedPortalRunSnapshot;
}
export interface EmployerBindInput extends EmployerIdentityReviewRequest {
  application_id: string;
  profile_id: string;
  admission_id: string;
}
export interface EmployerRevokeInput {
  application_id: string;
  profile_id: string;
  binding_id: string;
  expected_revision: number;
}
export type EmployerBindingResult = EmployerDestinationBinding | null;
