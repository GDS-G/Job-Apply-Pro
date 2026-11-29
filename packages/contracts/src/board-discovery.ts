import type {
  Application,
  Job,
  LinkedInSavedJobReview,
  PortalKind,
  WorkflowRunSnapshot,
} from "./index.js";

export interface BoardSourceCapture {
  run_id: string;
  workflow_id: string;
  browser_session_id: string;
  page_fingerprint: string;
  captured_at: string;
  review_fingerprint: string;
  assessment_fingerprint: string;
  capture_fingerprint: string;
}

export interface BoardSavedJobReview {
  source_kind:
    | "indeed-reviewed"
    | "dice-reviewed"
    | "careerbuilder-reviewed"
    | "monster-reviewed"
    | "glassdoor-reviewed"
    | "ziprecruiter-reviewed";
  portal: PortalKind;
  policy_version: "reviewed-board-source/1";
  normalizer_version: "board-observation-plan/1";
  external_id: string;
  title: string;
  employer: string;
  location: string | null;
  description: string;
  description_hash: string;
  source_url: string;
  content_fingerprint: string;
  capture: BoardSourceCapture;
  qualification_status: "NOT_EVALUATED";
}

export type BoardSourceReview = BoardSavedJobReview | LinkedInSavedJobReview;

export interface BoardLocalSaveInput {
  run_id: string;
  workflow_id: string;
  profile_id: string;
  browser_session_id: string;
  page_fingerprint: string;
}

export type BoardJobImportInput = Omit<BoardLocalSaveInput, "run_id"> & {
  content_fingerprint: string;
};

export interface BoardImportResult {
  outcome: "IMPORTED" | "EXISTING" | "STALE_REVIEW" | "SOURCE_CHANGED";
  application: Application | null;
  job: Job | null;
  workflow: WorkflowRunSnapshot | null;
  notice: string;
}
