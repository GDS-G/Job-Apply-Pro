import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type {
  BrowserProfileSnapshot,
  SearchConfiguration,
} from "@job-apply-pro/contracts";
import { SearchConfigurationPanel } from "./SearchConfigurationPanel";
const api = window.jobApplyPro.workbench;
const profile = "00000000-0000-4000-8000-000000000001";
const empty: SearchConfiguration = {
  bindings: [],
  policies: [],
  execution_available: false,
};
const browser: BrowserProfileSnapshot = {
  engine: "chrome",
  profile_name: "existing",
  state: "AVAILABLE",
  allowed_origins: ["https://www.linkedin.com"],
  session_count: 1,
  last_used_at: "2026-11-05T10:00:00Z",
  pending_cleanup_id: null,
};
beforeEach(() => {
  vi.spyOn(api, "getSearchConfiguration").mockResolvedValue(empty);
  vi.spyOn(api, "listBrowserProfiles").mockResolvedValue([browser]);
  vi.spyOn(api, "cancelSearchConfigurationReview").mockResolvedValue();
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
async function bindingForm() {
  return within(
    await screen.findByRole("form", { name: "New account binding" }),
  );
}
it("offers providers, existing profiles, explicit unknown behavior and no execution", async () => {
  render(<SearchConfigurationPanel profileId={profile} />);
  const form = await bindingForm();
  for (const provider of [
    "LINKEDIN",
    "DICE",
    "CAREERBUILDER",
    "INDEED",
    "GLASSDOOR",
    "MONSTER",
    "ZIPRECRUITER",
    "GREENHOUSE",
  ])
    expect(form.getByRole("option", { name: provider })).toBeInTheDocument();
  expect(
    screen.getByText(/Missing required evidence is never eligible/),
  ).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: /Run|Start|Execute/ }),
  ).not.toBeInTheDocument();
});
it("saves existing engine/profile/origin and revision once, showing cancellation", async () => {
  let finish!: (value: null) => void;
  const save = vi.spyOn(api, "saveAccountBinding").mockImplementation(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  render(<SearchConfigurationPanel profileId={profile} />);
  const form = await bindingForm();
  fireEvent.change(form.getByLabelText("Existing browser profile"), {
    target: { value: "0" },
  });
  fireEvent.change(form.getByLabelText(/Allowed exact/), {
    target: { value: browser.allowed_origins[0] },
  });
  fireEvent.submit(screen.getByRole("form", { name: "New account binding" }));
  fireEvent.submit(screen.getByRole("form", { name: "New account binding" }));
  expect(save).toHaveBeenCalledOnce();
  expect(save).toHaveBeenCalledWith(
    profile,
    expect.objectContaining({
      expected_revision: 0,
      binding: expect.objectContaining({
        profile_id: profile,
        browser_engine: "chrome",
        browser_profile_name: "existing",
        enabled: false,
        allowed_origins: browser.allowed_origins,
      }),
    }),
  );
  await act(async () => finish(null));
  expect(screen.getByRole("status")).toHaveTextContent("Save cancelled");
});
it("does not show old candidate load after switching and cancels its review", async () => {
  let finish!: (value: SearchConfiguration) => void;
  vi.mocked(api.getSearchConfiguration).mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  const view = render(<SearchConfigurationPanel profileId={profile} />);
  view.rerender(<SearchConfigurationPanel profileId="other" />);
  await bindingForm();
  await act(async () =>
    finish({
      ...empty,
      bindings: [
        {
          binding: {
            id: "old",
            profile_id: profile,
            portal: "DICE",
            browser_engine: "chrome",
            browser_profile_name: "old",
            enabled: false,
            allowed_origins: [],
          },
          revision: 77,
        },
      ],
    }),
  );
  expect(screen.queryByText(/revision 77/)).not.toBeInTheDocument();
  expect(api.cancelSearchConfigurationReview).toHaveBeenCalledWith(profile);
});
it("surfaces stale save without retrying and supports reload", async () => {
  const save = vi
    .spyOn(api, "saveAccountBinding")
    .mockRejectedValue(new Error("stale"));
  render(<SearchConfigurationPanel profileId={profile} />);
  const form = await bindingForm();
  fireEvent.change(form.getByLabelText("Existing browser profile"), {
    target: { value: "0" },
  });
  fireEvent.change(form.getByLabelText(/Allowed exact/), {
    target: { value: browser.allowed_origins[0] },
  });
  fireEvent.submit(screen.getByRole("form", { name: "New account binding" }));
  await screen.findByRole("alert");
  expect(save).toHaveBeenCalledOnce();
  fireEvent.click(
    screen.getByRole("button", { name: "Reload saved searches" }),
  );
  await waitFor(() =>
    expect(screen.queryByRole("alert")).not.toBeInTheDocument(),
  );
});

it("pins the selected binding revision and preserves explicit unsupported filters", async () => {
  const binding = {
    id: "binding",
    profile_id: profile,
    portal: "LINKEDIN" as const,
    browser_engine: "chrome" as const,
    browser_profile_name: "existing",
    allowed_origins: browser.allowed_origins,
    enabled: true,
  };
  vi.mocked(api.getSearchConfiguration).mockResolvedValue({
    ...empty,
    bindings: [{ binding, revision: 4 }],
  });
  const save = vi.spyOn(api, "saveSearchPolicy").mockResolvedValue(null);
  render(<SearchConfigurationPanel profileId={profile} />);
  const form = within(
    await screen.findByRole("form", { name: "New saved search" }),
  );
  fireEvent.change(form.getByLabelText("Candidate account binding"), {
    target: { value: "binding" },
  });
  fireEvent.change(form.getByLabelText("Saved search HTTPS URL"), {
    target: { value: "https://www.linkedin.com/jobs/search?keywords=python" },
  });
  fireEvent.change(form.getByLabelText("titles (one per line)"), {
    target: { value: "Engineer\nDeveloper" },
  });
  fireEvent.change(form.getByLabelText("minimum compensation (UNKNOWN)"), {
    target: { value: "150000" },
  });
  fireEvent.submit(screen.getByRole("form", { name: "New saved search" }));
  await screen.findByRole("status");
  expect(save).toHaveBeenCalledWith(
    profile,
    expect.objectContaining({
      expected_revision: 0,
      policy: expect.objectContaining({
        account_binding_id: "binding",
        account_binding_revision: 4,
        saved_search_url:
          "https://www.linkedin.com/jobs/search?keywords=python",
        filters: expect.objectContaining({
          titles: ["Engineer", "Developer"],
          minimum_compensation: 150000,
          remote: null,
        }),
      }),
    }),
  );
});
