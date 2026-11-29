import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ready } from "../../test-fixtures/application-authority";
import {
  scheduledGrant,
  scheduledReview,
} from "../../test-fixtures/scheduled-application";
import { ScheduledApplicationPanel } from "./ScheduledApplicationPanel";
const api = window.jobApplyPro.workbench;
let review = scheduledReview();
beforeEach(() => {
  vi.restoreAllMocks();
  review = scheduledReview();
  vi.spyOn(api, "getRecurringConfiguration").mockResolvedValue({
    execution_available: false,
    execution_mode: "OFFLINE_ONLY",
    schedules: [review.preview.schedule],
    budget: review.preview.budget,
    summaries: [],
  });
  vi.spyOn(api, "listApplicationAuthorities").mockResolvedValue([
    review.preview.authorization,
  ]);
  vi.spyOn(api, "listScheduledApplications").mockResolvedValue([]);
  vi.spyOn(api, "approveScheduledApplication").mockResolvedValue(null);
  vi.spyOn(api, "revokeScheduledApplication").mockResolvedValue(null);
  vi.spyOn(api, "cancelScheduledApplicationReview").mockResolvedValue();
});
afterEach(cleanup);
async function load() {
  fireEvent.click(
    screen.getByRole("button", { name: "Refresh scheduled applications" }),
  );
  await screen.findByLabelText("Enabled application schedule");
}
function select() {
  fireEvent.change(screen.getByLabelText("Enabled application schedule"), {
    target: { value: review.preview.schedule.policy.id },
  });
  fireEvent.change(
    screen.getByLabelText("Existing approved application authority"),
    { target: { value: review.preview.authorization.id } },
  );
}
it("has no reads or scheduling effects on mount", () => {
  render(<ScheduledApplicationPanel snapshot={ready} disabled={false} />);
  expect(api.listScheduledApplications).not.toHaveBeenCalled();
  expect(api.approveScheduledApplication).not.toHaveBeenCalled();
  expect(screen.getByText(/No new search/)).toBeInTheDocument();
});
it("requires exact saved schedule and existing authority selections", async () => {
  render(<ScheduledApplicationPanel snapshot={ready} disabled={false} />);
  await load();
  const button = screen.getByRole("button", {
    name: "Review and schedule this application once",
  });
  expect(button).toBeDisabled();
  select();
  expect(button).toBeEnabled();
  fireEvent.click(button);
  await screen.findByText("Scheduled application review cancelled.");
  expect(api.approveScheduledApplication).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({
      profile_id: ready.profile_id,
      application_id: ready.application_id,
      schedule_id: review.preview.schedule.policy.id,
      authorization_id: review.preview.authorization.id,
      expected_authorization_revision: 1,
    }),
  );
});
it("cancels a pending native review when candidate scope changes", async () => {
  let finish!: (value: null) => void;
  vi.mocked(api.approveScheduledApplication).mockReturnValue(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const view = render(
    <ScheduledApplicationPanel snapshot={ready} disabled={false} />,
  );
  await load();
  select();
  fireEvent.click(
    screen.getByRole("button", {
      name: "Review and schedule this application once",
    }),
  );
  view.rerender(
    <ScheduledApplicationPanel
      snapshot={{ ...ready, application_id: "other" }}
      disabled={false}
    />,
  );
  await waitFor(() =>
    expect(api.cancelScheduledApplicationReview).toHaveBeenCalledTimes(1),
  );
  await act(async () => finish(null));
  expect(
    screen.queryByText("Scheduled application review cancelled."),
  ).not.toBeInTheDocument();
});
it("shows restart-held grants and allows explicit revocation", async () => {
  const grant = { ...scheduledGrant(review), current_runtime: false };
  vi.mocked(api.listScheduledApplications).mockResolvedValue([grant]);
  render(<ScheduledApplicationPanel snapshot={ready} disabled={false} />);
  await load();
  expect(screen.getByText("Restart review required")).toBeInTheDocument();
  fireEvent.click(
    screen.getByRole("button", {
      name: `Revoke scheduled application ${grant.id}`,
    }),
  );
  await screen.findByText("Revocation cancelled.");
  expect(api.revokeScheduledApplication).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({ grant_id: grant.id, expected_revision: 1 }),
  );
});
