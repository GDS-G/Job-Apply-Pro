export const runtimeProviders = [
  "LINKEDIN",
  "DICE",
  "CAREERBUILDER",
  "INDEED",
  "GLASSDOOR",
  "MONSTER",
  "ZIPRECRUITER",
  "GREENHOUSE",
  "WORKDAY",
  "TALEO",
  "COMPANY_CAREERS",
] as const;
export type RuntimeProvider = (typeof runtimeProviders)[number];
export interface RuntimeCapabilities {
  browser_enabled: boolean;
  field_execution_enabled: boolean;
  submission_review_enabled: boolean;
  providers: RuntimeProvider[];
}
export interface RuntimeCapabilityRecord {
  schema_version: 1;
  revision: number;
  capabilities: RuntimeCapabilities;
}
export interface RuntimeCapabilityState {
  active: RuntimeCapabilities;
  saved: RuntimeCapabilityRecord;
  restart_required: boolean;
}
export interface RuntimeCapabilityUpdate {
  expected_revision: number;
  capabilities: RuntimeCapabilities;
}
export interface RuntimeCapabilityApi {
  getRuntimeCapabilities(): Promise<RuntimeCapabilityState>;
  saveRuntimeCapabilitiesReviewed(
    command: RuntimeCapabilityUpdate,
  ): Promise<RuntimeCapabilityState | null>;
  cancelRuntimeCapabilityReview(): Promise<void>;
}
