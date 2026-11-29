import type { BoardJobIdentity } from "./board-adapters.js";
import type { EmployerSourceContext } from "./employer-handoff.js";
import type { BrowserEngine, SupervisedPortalRunSnapshot } from "./index.js";

export interface BoardApplicationPreview {
  policy_version: "saved-board-launch/1";
  phase: "OPEN" | "START" | "READY";
  context: EmployerSourceContext;
  job: BoardJobIdentity;
  title: string;
  employer: string;
  run_id: string;
  browser_session_id: string;
  profile_name: string;
  engine: BrowserEngine;
  origin: string;
  page_fingerprint: string;
  browser_authority: {
    browser_context_id: string;
    account_context_fingerprint: string;
    current_url_fingerprint: string;
  };
  control_key: string | null;
  control_label: string | null;
  review_fingerprint: string;
}
export interface BoardApplicationReview {
  application_id: string;
  profile_id: string;
  review_id: string;
}
export interface BoardApplicationApproval {
  expected_review_fingerprint: string;
  confirmation_phrase: "OPEN REVIEWED SAVED BOARD APPLICATION";
}
export interface BoardApplicationResult {
  application_id: string;
  profile_id: string;
  phase: BoardApplicationPreview["phase"];
  run: SupervisedPortalRunSnapshot;
}
