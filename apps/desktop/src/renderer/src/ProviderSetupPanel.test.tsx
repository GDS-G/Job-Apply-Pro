import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ProviderSetupPanel } from "./ProviderSetupPanel";
const api = window.jobApplyPro.workbench;
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
beforeEach(() => {
  vi.spyOn(api, "reviewAndOpenProviderSetup").mockResolvedValue(null);
  vi.spyOn(api, "listProviderSetupSessions").mockResolvedValue([]);
  vi.spyOn(api, "cancelProviderSetupReview").mockResolvedValue();
});
it("requires explicit review and makes no network call on mount", async () => {
  render(
    <ProviderSetupPanel profileId="candidate" onClosed={() => undefined} />,
  );
  expect(api.reviewAndOpenProviderSetup).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText("Review manual sign-in"));
  await waitFor(() =>
    expect(api.reviewAndOpenProviderSetup).toHaveBeenCalledExactlyOnceWith(
      "candidate",
      "linkedin",
    ),
  );
});
it("suppresses duplicate clicks and stale results after candidate change", async () => {
  let resolve!: (value: null) => void;
  vi.mocked(api.reviewAndOpenProviderSetup).mockImplementation(
    () =>
      new Promise((r) => {
        resolve = r;
      }),
  );
  const panel = render(
    <ProviderSetupPanel profileId="first" onClosed={() => undefined} />,
  );
  fireEvent.click(screen.getByText("Review manual sign-in"));
  fireEvent.click(screen.getByText("Review manual sign-in"));
  expect(api.reviewAndOpenProviderSetup).toHaveBeenCalledTimes(1);
  panel.rerender(
    <ProviderSetupPanel profileId="second" onClosed={() => undefined} />,
  );
  await act(async () => resolve(null));
  expect(api.cancelProviderSetupReview).toHaveBeenCalledWith("first");
  expect(api.listProviderSetupSessions).not.toHaveBeenCalled();
});
