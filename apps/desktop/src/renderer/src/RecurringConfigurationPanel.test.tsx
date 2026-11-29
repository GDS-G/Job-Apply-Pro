import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { RecurringConfiguration } from "@job-apply-pro/contracts";
import { RecurringConfigurationPanel } from "./RecurringConfigurationPanel";
const empty: RecurringConfiguration = {
  execution_available: false,
  execution_mode: "OFFLINE_ONLY",
  schedules: [],
  budget: null,
  summaries: [],
};
beforeEach(() => vi.restoreAllMocks());
afterEach(cleanup);
it("saves a disabled offline schedule with candidate scope and revision", async () => {
  vi.spyOn(
    window.jobApplyPro.workbench,
    "getRecurringConfiguration",
  ).mockResolvedValue(empty);
  const save = vi.spyOn(window.jobApplyPro.workbench, "saveRecurringSchedule");
  render(<RecurringConfigurationPanel profileId="candidate-a" />);
  fireEvent.click(await screen.findByRole("button", { name: "Save schedule" }));
  await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
  expect(save.mock.calls[0]?.[0]).toBe("candidate-a");
  expect(save.mock.calls[0]?.[1]).toMatchObject({
    expected_revision: 0,
    policy: {
      profile_id: "candidate-a",
      enabled: false,
      time_zone: "UTC",
      hour: 9,
    },
  });
  expect(
    screen.getByText(
      /Saving a schedule or budget does not execute applications/,
    ),
  ).toBeInTheDocument();
});
it("fences old candidate responses", async () => {
  let resolve!: (value: RecurringConfiguration) => void;
  vi.spyOn(window.jobApplyPro.workbench, "getRecurringConfiguration")
    .mockImplementationOnce(
      () =>
        new Promise((r) => {
          resolve = r;
        }),
    )
    .mockResolvedValue(empty);
  const { rerender } = render(
    <RecurringConfigurationPanel profileId="candidate-a" />,
  );
  rerender(<RecurringConfigurationPanel profileId="candidate-b" />);
  await screen.findByRole("button", { name: "Save budget" });
  await act(async () =>
    resolve({
      ...empty,
      budget: {
        profile_id: "candidate-a",
        revision: 4,
        max_dispatches_per_utc_day: 99,
      },
    }),
  );
  expect(screen.getByLabelText("Maximum dispatches per UTC day")).toHaveValue(
    0,
  );
});
it("prevents repeated saves and exposes conflicts for reload", async () => {
  vi.spyOn(
    window.jobApplyPro.workbench,
    "getRecurringConfiguration",
  ).mockResolvedValue(empty);
  let reject!: (reason: Error) => void;
  const save = vi
    .spyOn(window.jobApplyPro.workbench, "saveRecurringBudget")
    .mockImplementation(
      () =>
        new Promise((_resolve, r) => {
          reject = r;
        }),
    );
  render(<RecurringConfigurationPanel profileId="candidate-a" />);
  const button = await screen.findByRole("button", { name: "Save budget" });
  fireEvent.click(button);
  fireEvent.click(button);
  expect(save).toHaveBeenCalledTimes(1);
  await act(async () => reject(new Error("409")));
  expect(screen.getByRole("alert")).toHaveTextContent("Reload before retrying");
});
