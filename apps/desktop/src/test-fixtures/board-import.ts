import type {
  BoardImportResult,
  BoardSourceReview,
  PortalKind,
  SupervisedBoardAssessment,
  SupervisedPortalRunSnapshot,
} from "@job-apply-pro/contracts";
import {
  imported as linkedInImported,
  savedSource as linkedInSource,
  run as linkedInRun,
  workflow,
  input,
} from "./linkedin-import.js";
export { workflow, input };
export const boards = [
  "LINKEDIN",
  "INDEED",
  "DICE",
  "CAREERBUILDER",
  "MONSTER",
  "GLASSDOOR",
  "ZIPRECRUITER",
] as const;
export function boardFixture(portal: (typeof boards)[number] = "DICE") {
  const sourceKind = (
    {
      LINKEDIN: "linkedin-reviewed",
      INDEED: "indeed-reviewed",
      DICE: "dice-reviewed",
      CAREERBUILDER: "careerbuilder-reviewed",
      MONSTER: "monster-reviewed",
      GLASSDOOR: "glassdoor-reviewed",
      ZIPRECRUITER: "ziprecruiter-reviewed",
    } as const
  )[portal];
  const urls: Record<(typeof boards)[number], string> = {
    LINKEDIN: linkedInRun.current_url,
    INDEED: "https://www.indeed.com/viewjob?jk=0123456789abcdef",
    DICE: "https://www.dice.com/job-detail/123e4567-e89b-12d3-a456-426614174000",
    CAREERBUILDER: "https://www.careerbuilder.com/job/J12345678901",
    MONSTER:
      "https://www.monster.com/job-openings/engineer--123e4567-e89b-12d3-a456-426614174000",
    GLASSDOOR:
      "https://www.glassdoor.com/job-listing/engineer.htm?jl=123456789",
    ZIPRECRUITER:
      "https://www.ziprecruiter.com/jobs/acme/engineer?jid=0123456789abcdef",
  };
  const url = urls[portal];
  const run: SupervisedPortalRunSnapshot = {
    ...linkedInRun,
    portal,
    current_url: url,
    allowed_origins: [new URL(url).origin],
    current_match: { ...linkedInRun.current_match!, portal },
  };
  const source: BoardSourceReview =
    portal === "LINKEDIN"
      ? linkedInSource
      : {
          ...linkedInSource,
          source_kind: sourceKind as Exclude<
            typeof sourceKind,
            "linkedin-reviewed"
          >,
          portal: portal as PortalKind,
          policy_version: "reviewed-board-source/1",
          normalizer_version: "board-observation-plan/1",
          source_url: url,
          capture: {
            ...linkedInSource.capture,
            assessment_fingerprint: "a".repeat(64),
            capture_fingerprint: "b".repeat(64),
          },
        };
  const imported: BoardImportResult = {
    ...linkedInImported,
    job: { ...linkedInImported.job!, source: sourceKind, source_url: url },
  };
  const review: SupervisedBoardAssessment = {
    run_id: run.id,
    browser_session_id: run.browser_session_id,
    captured_at: source.capture.captured_at,
    review_fingerprint: "c".repeat(64),
    read_only: true,
    assessment: {
      policy_version: "board-observation-plan/1",
      portal,
      source_url: url,
      source_origin: new URL(url).origin,
      page_fingerprint: run.page_fingerprint,
      stage: "JOB_DETAIL",
      disposition: "READ_ONLY",
      job: { portal, external_id: source.external_id, canonical_url: url },
      posting: {
        external_id: source.external_id,
        employer: source.employer,
        title: source.title,
        location: source.location,
        description: source.description,
        requirements: [],
        source_url: url,
      },
      launch_routes: [],
      form: null,
      reasons: [],
      assessment_fingerprint: "d".repeat(64),
      production_validated: false,
    },
  };
  return { source, run, imported, review };
}
