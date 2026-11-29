import {
  fireEvent,
  render,
  screen,
  waitFor,
  cleanup,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { RuntimeCapabilityPanel } from "./RuntimeCapabilityPanel";
const off = {
  browser_enabled: false,
  field_execution_enabled: false,
  submission_review_enabled: false,
  providers: [],
};
const initial = {
  active: off,
  saved: { schema_version: 1 as const, revision: 0, capabilities: off },
  restart_required: false,
};
beforeEach(() => {
  vi.spyOn(
    window.jobApplyPro.workbench,
    "getRuntimeCapabilities",
  ).mockResolvedValue(initial);
  vi.spyOn(
    window.jobApplyPro.workbench,
    "saveRuntimeCapabilitiesReviewed",
  ).mockResolvedValue(null);
  vi.spyOn(
    window.jobApplyPro.workbench,
    "cancelRuntimeCapabilityReview",
  ).mockResolvedValue();
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
it("shows disabled defaults and separate final review", async () => {
  render(<RuntimeCapabilityPanel />);
  expect(
    await screen.findByText(/Active now: browser runs disabled/),
  ).toBeInTheDocument();
  expect(
    screen.getByText(/Final submission needs its own exact review/),
  ).toBeInTheDocument();
  expect(
    screen.getByLabelText("Enable reviewed browser and search runs"),
  ).not.toBeChecked();
});
it("requires a provider, then sends only bounded configuration for native review", async () => {
  render(<RuntimeCapabilityPanel />);
  const browser = await screen.findByLabelText(
    "Enable reviewed browser and search runs",
  );
  fireEvent.click(browser);
  expect(
    screen.getByRole("button", { name: "Review settings for next start" }),
  ).toBeDisabled();
  fireEvent.click(screen.getByLabelText("LINKEDIN"));
  fireEvent.click(
    screen.getByLabelText(
      "Enable reviewed fields, resume uploads and non-final Next",
    ),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Review settings for next start" }),
  );
  await waitFor(() =>
    expect(
      window.jobApplyPro.workbench.saveRuntimeCapabilitiesReviewed,
    ).toHaveBeenCalledExactlyOnceWith({
      expected_revision: 0,
      capabilities: {
        browser_enabled: true,
        field_execution_enabled: true,
        submission_review_enabled: false,
        providers: ["LINKEDIN"],
      },
    }),
  );
});
it("shows saved pending state without claiming the backend changed", async () => {
  const enabled = {
    browser_enabled: true,
    field_execution_enabled: false,
    submission_review_enabled: false,
    providers: ["LINKEDIN" as const],
  };
  vi.mocked(
    window.jobApplyPro.workbench.saveRuntimeCapabilitiesReviewed,
  ).mockResolvedValue({
    active: off,
    saved: { schema_version: 1, revision: 1, capabilities: enabled },
    restart_required: true,
  });
  render(<RuntimeCapabilityPanel />);
  await screen.findByText(/Active now/);
  fireEvent.click(
    screen.getByRole("button", { name: "Review settings for next start" }),
  );
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Nothing running has been stopped or restarted",
  );
  expect(
    screen.getByText(/Active now: browser runs disabled/),
  ).toBeInTheDocument();
});
it("cancels review on unmount and ignores late completion", async () => {
  let finish!: (v: null) => void;
  vi.mocked(
    window.jobApplyPro.workbench.saveRuntimeCapabilitiesReviewed,
  ).mockReturnValue(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const rendered = render(<RuntimeCapabilityPanel />);
  await screen.findByText(/Active now/);
  fireEvent.click(
    screen.getByRole("button", { name: "Review settings for next start" }),
  );
  expect(
    screen.getByRole("button", { name: "Review settings for next start" }),
  ).toBeDisabled();
  rendered.unmount();
  expect(
    window.jobApplyPro.workbench.cancelRuntimeCapabilityReview,
  ).toHaveBeenCalledOnce();
  finish(null);
});
it("shows failed loading without inventing active settings", async () => {
  vi.mocked(
    window.jobApplyPro.workbench.getRuntimeCapabilities,
  ).mockRejectedValue(new Error("bad"));
  render(<RuntimeCapabilityPanel />);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "No capabilities were changed",
  );
  expect(screen.queryByText(/Active now/)).toBeNull();
});
