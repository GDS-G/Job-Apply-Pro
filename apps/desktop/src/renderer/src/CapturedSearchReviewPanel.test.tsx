import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type {
  CapturedSearchReviewResult,
  SearchConfiguration,
  SupervisedPortalRunSnapshot,
  WorkflowRunSnapshot,
} from "@job-apply-pro/contracts";
import { CapturedSearchReviewPanel } from "./CapturedSearchReviewPanel";
const api = window.jobApplyPro.workbench;
const configuration = {
  bindings: [],
  policies: [
    {
      policy: {
        id: "policy",
        profile_id: "candidate",
        account_binding_id: "binding",
        account_binding_revision: 1,
        greenhouse_board_token: null,
        max_pages: 1,
        max_results: 20,
        filters: {
          titles: [],
          employers: [],
          locations: [],
          required_keywords: [],
          excluded_keywords: [],
          remote: null,
          minimum_compensation: null,
          maximum_posting_age_days: null,
          maximum_travel_percent: null,
          clearance: null,
          sponsorship: null,
          industry: null,
          seniority: null,
        },
        enabled: true,
        portal: "LINKEDIN",
        saved_search_url:
          "https://www.linkedin.com/jobs/search?keywords=python",
      },
      revision: 3,
    },
  ],
  execution_available: false,
} satisfies SearchConfiguration;
const run = {
  id: "run",
  workflow_id: "workflow",
  portal: "LINKEDIN",
  current_url: configuration.policies[0]!.policy.saved_search_url,
  state: "AWAITING_USER",
  browser_session_id: "session",
  page_fingerprint: "page",
} as SupervisedPortalRunSnapshot;
const result: CapturedSearchReviewResult = {
  policy_id: "policy",
  policy_revision: 3,
  pages_observed: 1,
  listings: [],
  truncated: true,
  mode: "CACHED_CAPTURE_ONLY",
  source_url: run.current_url,
  page_fingerprint: "page",
  captured_at: "2026-11-05T17:00:00Z",
  navigation_performed: false,
  applications_created: 0,
};
beforeEach(() => {
  vi.spyOn(api, "listSupervisedPortalRuns").mockResolvedValue([
    run,
    { ...run, id: "other", workflow_id: "other" },
  ]);
  vi.spyOn(api, "listWorkflows").mockResolvedValue([
    { workflow_id: "workflow", profile_id: "candidate" },
  ] as WorkflowRunSnapshot[]);
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
async function select() {
  fireEvent.click(
    screen.getByRole("button", { name: "Load local captured runs" }),
  );
  await screen.findByRole("option", { name: /AWAITING_USER/ });
  fireEvent.change(screen.getByLabelText("Saved policy for capture"), {
    target: { value: "policy" },
  });
  fireEvent.change(screen.getByLabelText("Existing captured run"), {
    target: { value: "run" },
  });
}
it("reviews exact cached pins for this candidate only and never auto-runs", async () => {
  const review = vi
    .spyOn(api, "reviewCapturedSearch")
    .mockResolvedValue(result);
  render(
    <CapturedSearchReviewPanel
      profileId="candidate"
      configuration={configuration}
    />,
  );
  expect(review).not.toHaveBeenCalled();
  await select();
  expect(screen.getAllByRole("option", { name: /AWAITING_USER/ })).toHaveLength(
    1,
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Review cached results" }),
  );
  await screen.findByRole("status");
  expect(review).toHaveBeenCalledExactlyOnceWith("candidate", {
    reference: { policy_id: "policy", revision: 3 },
    run_id: "run",
    browser_session_id: "session",
    page_fingerprint: "page",
  });
  expect(screen.getByRole("status")).toHaveTextContent(
    "Additional results or pages were not reviewed",
  );
});
it("ignores pending results when the candidate changes and prevents duplicate clicks", async () => {
  let finish!: (value: CapturedSearchReviewResult) => void;
  const review = vi.spyOn(api, "reviewCapturedSearch").mockImplementation(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  const view = render(
    <CapturedSearchReviewPanel
      profileId="candidate"
      configuration={configuration}
    />,
  );
  await select();
  fireEvent.click(
    screen.getByRole("button", { name: "Review cached results" }),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Review cached results" }),
  );
  expect(review).toHaveBeenCalledOnce();
  view.rerender(
    <CapturedSearchReviewPanel
      profileId="other"
      configuration={configuration}
    />,
  );
  await act(async () => finish(result));
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Load local captured runs" }),
    ).toBeEnabled(),
  );
});
