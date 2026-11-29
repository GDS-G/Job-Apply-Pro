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
  RecurringSearchGrant,
  SearchExecutionView,
} from "@job-apply-pro/contracts";
import { RecurringSearchPanel } from "./RecurringSearchPanel";
const api = window.jobApplyPro.workbench;
const source = {
  id: "capture",
  profile_id: "candidate",
  state: "COMPLETED",
  result: {},
  scope: {
    policy: {
      policy: {
        max_pages: 1,
        portal: "LINKEDIN",
        saved_search_url: "https://www.linkedin.com/jobs/search",
      },
    },
  },
} as SearchExecutionView;
const grant = {
  id: "grant",
  profile_id: "candidate",
  state: "ACTIVE",
  revision: 2,
  scope: source.scope,
  schedule: { time_zone: "UTC", hour: 9, minute: 0 },
  max_runs: 7,
  max_results_per_run: 20,
  expires_at: "2030-01-01T00:00:00Z",
} as RecurringSearchGrant;
beforeEach(() => {
  vi.spyOn(api, "reviewRecurringSearch").mockResolvedValue(grant);
  vi.spyOn(api, "listRecurringSearches").mockResolvedValue([]);
  vi.spyOn(api, "cancelRecurringSearchReview").mockResolvedValue();
  vi.spyOn(api, "controlRecurringSearch").mockResolvedValue(null);
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
function ready() {
  render(<RecurringSearchPanel profileId="candidate" executions={[source]} />);
  fireEvent.change(screen.getByLabelText("Reviewed source capture"), {
    target: { value: "capture" },
  });
  fireEvent.change(
    screen.getByLabelText("Expiry (ISO timestamp with time zone)"),
    { target: { value: "2030-01-01T00:00:00Z" } },
  );
}
it("mount is read-only without even automatic history loading", () => {
  render(<RecurringSearchPanel profileId="candidate" executions={[source]} />);
  expect(api.listRecurringSearches).not.toHaveBeenCalled();
  expect(api.reviewRecurringSearch).not.toHaveBeenCalled();
  expect(api.controlRecurringSearch).not.toHaveBeenCalled();
  expect(screen.getByText(/No missed catch-up/)).toBeInTheDocument();
});
it("sends only explicit bounded schedule intent", async () => {
  ready();
  fireEvent.click(screen.getByText("Review recurring read-only permission"));
  await waitFor(() =>
    expect(api.reviewRecurringSearch).toHaveBeenCalledExactlyOnceWith(
      "candidate",
      {
        source_execution_id: "capture",
        time_zone: "UTC",
        hour: 9,
        minute: 0,
        weekdays: [0, 1, 2, 3, 4],
        expires_at: "2030-01-01T00:00:00Z",
        max_runs: 7,
        max_results_per_run: 20,
      },
    ),
  );
  expect(await screen.findByText("Pause grant")).toBeInTheDocument();
});
it("suppresses repeated clicks and never retries uncertain responses", async () => {
  let fail!: (reason: Error) => void;
  vi.mocked(api.reviewRecurringSearch).mockImplementation(
    () => new Promise((_, reject) => (fail = reject)),
  );
  ready();
  const button = screen.getByText("Review recurring read-only permission");
  fireEvent.click(button);
  fireEvent.click(button);
  expect(api.reviewRecurringSearch).toHaveBeenCalledOnce();
  await act(async () => fail(new Error("lost")));
  expect(screen.getByRole("alert")).toHaveTextContent(
    "never retried automatically",
  );
  expect(api.reviewRecurringSearch).toHaveBeenCalledOnce();
});
it("candidate navigation clears scope and discards stale responses", async () => {
  let finish!: (g: RecurringSearchGrant[]) => void;
  vi.mocked(api.listRecurringSearches).mockImplementation(
    () => new Promise((r) => (finish = r)),
  );
  const view = render(
    <RecurringSearchPanel profileId="candidate" executions={[source]} />,
  );
  fireEvent.click(screen.getByText("Load recurring history"));
  view.rerender(<RecurringSearchPanel profileId="other" executions={[]} />);
  await act(async () => finish([grant]));
  expect(screen.queryByText("Pause grant")).not.toBeInTheDocument();
  expect(api.cancelRecurringSearchReview).toHaveBeenCalledWith("candidate");
  expect(screen.getByLabelText("Reviewed source capture")).toHaveValue("");
});
it("unmount cancels native review scope", () => {
  const view = render(
    <RecurringSearchPanel profileId="candidate" executions={[]} />,
  );
  view.unmount();
  expect(api.cancelRecurringSearchReview).toHaveBeenCalledExactlyOnceWith(
    "candidate",
  );
});
it("loads scoped history and pauses only the displayed grant revision", async () => {
  vi.mocked(api.listRecurringSearches).mockResolvedValue([grant]);
  render(<RecurringSearchPanel profileId="candidate" executions={[]} />);
  fireEvent.click(screen.getByText("Load recurring history"));
  fireEvent.click(await screen.findByText("Pause grant"));
  await waitFor(() =>
    expect(api.controlRecurringSearch).toHaveBeenCalledExactlyOnceWith(
      "candidate",
      "grant",
      { expected_revision: 2, action: "PAUSE" },
    ),
  );
});
