import type { BrowserSessionSnapshot } from "./index.js";
export type SetupProvider =
  | "linkedin"
  | "indeed"
  | "dice"
  | "careerbuilder"
  | "monster"
  | "glassdoor"
  | "ziprecruiter";
export interface ProviderSetupReview {
  id: string;
  scope: {
    profile_id: string;
    provider: SetupProvider;
    browser_session_id: string;
  };
  profile_name: string;
  start_url: string;
  allowed_origins: string[];
  expires_at: string;
  review_fingerprint: string;
}
export interface ProviderSetupApproval {
  expected_review_fingerprint: string;
  confirmation_phrase: "OPEN MANUAL PROVIDER SIGN IN";
}
export interface ProviderSetupApi {
  previewProviderSetup(
    profile: string,
    provider: SetupProvider,
  ): Promise<ProviderSetupReview>;
  openProviderSetup(
    profile: string,
    review: string,
    approval: ProviderSetupApproval,
  ): Promise<BrowserSessionSnapshot>;
  listProviderSetupSessions(
    profile: string,
    provider: SetupProvider,
  ): Promise<BrowserSessionSnapshot[]>;
  closeProviderSetup(
    profile: string,
    session: string,
  ): Promise<BrowserSessionSnapshot>;
}
export interface ProviderSetupDesktopApi {
  reviewAndOpenProviderSetup(
    profile: string,
    provider: SetupProvider,
  ): Promise<BrowserSessionSnapshot | null>;
  listProviderSetupSessions(
    profile: string,
    provider: SetupProvider,
  ): Promise<BrowserSessionSnapshot[]>;
  closeProviderSetup(
    profile: string,
    session: string,
  ): Promise<BrowserSessionSnapshot>;
  cancelProviderSetupReview(profile: string): Promise<void>;
}
