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
  SearchConfiguration,
  SearchExecutionView,
} from "@job-apply-pro/contracts";
import { LiveSearchPanel } from "./LiveSearchPanel";
const api = window.jobApplyPro.workbench;
const config: SearchConfiguration = {
  execution_available: false,
  bindings: [],
  policies: [
    {
      revision: 2,
      policy: {
        id: "policy",
        profile_id: "candidate",
        account_binding_id: "binding",
        account_binding_revision: 1,
        enabled: true,
        portal: "LINKEDIN",
        saved_search_url: "https://www.linkedin.com/jobs/search?q=python",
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
      },
    },
  ],
};
const execution: SearchExecutionView = {
  id: "execution",
  profile_id: "candidate",
  revision: 1,
  state: "AWAITING_ACCOUNT",
  scope: {
    execution_id: "execution",
    profile_id: "candidate",
    browser_session_id: "session",
    policy: config.policies[0]!,
    account: {
      revision: 1,
      binding: {
        id: "binding",
        profile_id: "candidate",
        portal: "LINKEDIN",
        browser_engine: "chromium",
        browser_profile_name: "existing",
        allowed_origins: ["https://www.linkedin.com"],
        enabled: true,
      },
    },
  },
  open_review_fingerprint: "a".repeat(64),
  expires_at: "2030-01-01T00:00:00Z",
  account_review: null,
  result: null,
  hold_reason: null,
  notice: "One page only",
};
beforeEach(() => {
  vi.spyOn(api, "cancelSearchExecutionReview").mockResolvedValue();
  vi.spyOn(api, "listSearchExecutions").mockResolvedValue([]);
  vi.spyOn(api, "reviewAndOpenSearch").mockResolvedValue(execution);
  vi.spyOn(api, "reviewAndCaptureSearch").mockResolvedValue({
    ...execution,
    state: "HELD",
    hold_reason: "SEARCH_CAPTURE_EVIDENCE_UNAVAILABLE",
  });
  vi.spyOn(api, "closeSearchExecution").mockResolvedValue({
    ...execution,
    state: "HELD",
    hold_reason: "SEARCH_CLOSED_BY_USER",
  });
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
function open() {
  fireEvent.change(screen.getByLabelText("Saved policy to open"), {
    target: { value: "policy" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Review and open saved search" }),
  );
}
it("uses independent open and account review with no application prerequisite", async () => {
  render(<LiveSearchPanel profileId="candidate" configuration={config} />);
  expect(api.listSearchExecutions).not.toHaveBeenCalled();
  open();
  await screen.findByRole("button", {
    name: "Review account and capture one page",
  });
  expect(api.reviewAndOpenSearch).toHaveBeenCalledExactlyOnceWith("candidate", {
    policy_id: "policy",
    revision: 2,
  });
  expect(api.reviewAndCaptureSearch).not.toHaveBeenCalled();
  fireEvent.click(
    screen.getByRole("button", { name: "Review account and capture one page" }),
  );
  await screen.findByText(/SEARCH_CAPTURE_EVIDENCE_UNAVAILABLE/);
  expect(api.reviewAndCaptureSearch).toHaveBeenCalledExactlyOnceWith(
    "candidate",
    "execution",
  );
});
it("cancel produces no apparent open or capture success", async () => {
  vi.mocked(api.reviewAndOpenSearch).mockResolvedValue(null);
  render(<LiveSearchPanel profileId="candidate" configuration={config} />);
  open();
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Review and open saved search" }),
    ).not.toBeDisabled(),
  );
  expect(
    screen.queryByRole("button", {
      name: "Review account and capture one page",
    }),
  ).not.toBeInTheDocument();
});
it("blocks repeated clicks and drops stale candidate results", async () => {
  let finish!: (value: SearchExecutionView) => void;
  vi.mocked(api.reviewAndOpenSearch).mockImplementation(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  const view = render(
    <LiveSearchPanel profileId="candidate" configuration={config} />,
  );
  open();
  fireEvent.click(
    screen.getByRole("button", { name: "Review and open saved search" }),
  );
  expect(api.reviewAndOpenSearch).toHaveBeenCalledOnce();
  view.rerender(<LiveSearchPanel profileId="other" configuration={config} />);
  await act(async () => finish(execution));
  expect(screen.queryByText(/State: AWAITING_ACCOUNT/)).not.toBeInTheDocument();
  expect(api.cancelSearchExecutionReview).toHaveBeenCalledWith("candidate");
});
it("displays explicit unknown and pagination holds with capture provenance", async () => {
  vi.mocked(api.listSearchExecutions).mockResolvedValue([
    {
      ...execution,
      state: "COMPLETED",
      result: {
        mode: "REVIEWED_SINGLE_PAGE",
        policy_id: "policy",
        policy_revision: 2,
        account_binding_id: "binding",
        account_binding_revision: 1,
        browser_session_id: "session",
        browser_engine: "chromium",
        browser_profile_name: "existing",
        source_url: config.policies[0]!.policy.saved_search_url!,
        page_fingerprint: "page",
        observation_sequence: 3,
        pages_observed: 1,
        authority_context: {
          browser_context_id: "a".repeat(43),
          account_context_fingerprint: "b".repeat(64),
          current_url_fingerprint: "c".repeat(64),
        },
        captured_at: "2026-11-05T18:00:00Z",
        truncated: true,
        listings: [],
        holds: ["UNKNOWN_FILTER_EVIDENCE", "PAGINATION_NOT_AUTHORIZED"],
        applications_created: 0,
      },
    },
  ]);
  render(<LiveSearchPanel profileId="candidate" configuration={config} />);
  fireEvent.click(
    screen.getByRole("button", { name: "Load search execution history" }),
  );
  await screen.findByText(/UNKNOWN_FILTER_EVIDENCE, PAGINATION_NOT_AUTHORIZED/);
  expect(screen.getByText(/No applications created/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Close search browser" }));
  await screen.findByText(/SEARCH_CLOSED_BY_USER/);
});
