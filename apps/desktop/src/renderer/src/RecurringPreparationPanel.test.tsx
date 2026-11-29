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
  RecurringPreparationView,
  RecurringSearchOccurrence,
} from "@job-apply-pro/contracts";
import { RecurringPreparationPanel } from "./RecurringPreparationPanel";
const api = window.jobApplyPro.workbench;
const listing = {
  canonical_identity: "identity",
  disposition: "NEW_ELIGIBLE",
  assessment: { eligible: true, outcome: "MATCH" },
  evidence: {
    title: "Engineer",
    employer: "Example",
    canonical_url: "https://www.dice.com/job-detail/example",
  },
};
const occurrence = {
  id: "occ",
  profile_id: "candidate",
  state: "COMPLETED",
  page_fingerprint: "page",
  occurrence: { local_date: "2026-11-08" },
  listings: [listing],
} as RecurringSearchOccurrence;
const row = {
  preparation: {
    id: "saved",
    profile_id: "candidate",
    state: "NEEDS_FULL_POSTING",
    applications_created: 0,
    listing,
    occurrence_id: "occ",
    created_at: "2026-11-08",
  },
  reviewed_workflow_id: null,
  notice: "No authority",
} as RecurringPreparationView;
beforeEach(() => {
  vi.spyOn(api, "prepareRecurringListing").mockResolvedValue(row);
  vi.spyOn(api, "listRecurringPreparations").mockResolvedValue([row]);
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
it("does not auto-load or prepare and only shows eligible candidates", () => {
  render(
    <RecurringPreparationPanel
      profileId="candidate"
      occurrences={[
        occurrence,
        { ...occurrence, id: "other", profile_id: "other" },
      ]}
    />,
  );
  expect(api.listRecurringPreparations).not.toHaveBeenCalled();
  expect(api.prepareRecurringListing).not.toHaveBeenCalled();
  expect(
    screen.getAllByRole("button", { name: /Prepare locally/ }),
  ).toHaveLength(1);
});
it("prepares locally and offers existing supervised review without browser launch", async () => {
  render(
    <RecurringPreparationPanel
      profileId="candidate"
      occurrences={[occurrence]}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: /Prepare locally/ }));
  await screen.findByText(/Needs full posting/);
  expect(api.prepareRecurringListing).toHaveBeenCalledExactlyOnceWith(
    "candidate",
    {
      occurrence_id: "occ",
      canonical_identity: "identity",
      expected_page_fingerprint: "page",
    },
  );
  expect(
    screen.getByRole("link", { name: /Go to supervised/ }),
  ).toHaveAttribute("href", "#supervised-posting-review");
});
it("opens only a resolved local workflow through the supplied callback", async () => {
  vi.mocked(api.listRecurringPreparations).mockResolvedValue([
    { ...row, reviewed_workflow_id: "workflow" },
  ]);
  const select = vi.fn();
  render(
    <RecurringPreparationPanel
      profileId="candidate"
      occurrences={[]}
      onSelectWorkflow={select}
    />,
  );
  fireEvent.click(screen.getByText("Reload prepared jobs"));
  fireEvent.click(await screen.findByText("Open local full-posting workspace"));
  expect(select).toHaveBeenCalledExactlyOnceWith("workflow");
});
it("ignores old candidate response and blocks duplicate click", async () => {
  let resolve!: (value: RecurringPreparationView) => void;
  vi.mocked(api.prepareRecurringListing).mockReturnValue(
    new Promise((r) => {
      resolve = r;
    }),
  );
  const view = render(
    <RecurringPreparationPanel
      profileId="candidate"
      occurrences={[occurrence]}
    />,
  );
  const button = screen.getByRole("button", { name: /Prepare locally/ });
  fireEvent.click(button);
  fireEvent.click(button);
  expect(api.prepareRecurringListing).toHaveBeenCalledTimes(1);
  view.rerender(
    <RecurringPreparationPanel profileId="other" occurrences={[]} />,
  );
  await act(async () => resolve(row));
  expect(screen.queryByText(/Needs full posting/)).not.toBeInTheDocument();
});
it("uncertain result never retries and directs reload", async () => {
  vi.mocked(api.prepareRecurringListing).mockRejectedValue(Error("uncertain"));
  render(
    <RecurringPreparationPanel
      profileId="candidate"
      occurrences={[occurrence]}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: /Prepare locally/ }));
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent("Reload prepared jobs"),
  );
  expect(api.prepareRecurringListing).toHaveBeenCalledTimes(1);
});
