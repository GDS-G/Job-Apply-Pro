import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ScheduledStepGrant } from "@job-apply-pro/contracts";
import { ScheduledStepPanel } from "./ScheduledStepPanel";
const profile = "profile-1";
const grant = {
  revision: 1,
  revoked: false,
  request: {
    id: "grant-1",
    profile_id: profile,
    expires_at: "2099-01-01T00:00:00Z",
    approval: {
      application_id: "app-1",
      run_id: "run-1",
      action: "REVIEW_FIELD",
      control_key: "<script>unsafe</script>",
    },
  },
} as ScheduledStepGrant;
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
describe("scheduled one-use grant panel", () => {
  it("shows explicit polling state and delegates a revision-bound native toggle", async () => {
    const status = {
      enabled: false,
      revision: 3,
      available: true,
      requires_open_app: true as const,
      final_submission_supported: false as const,
      active_step_count: 0,
      last_error: null,
    };
    vi.spyOn(
      window.jobApplyPro.workbench,
      "getScheduledStepPolling",
    ).mockResolvedValue(status);
    const toggle = vi
      .spyOn(window.jobApplyPro.workbench, "setScheduledStepPolling")
      .mockResolvedValue(null);
    render(
      <ScheduledStepPanel profileId={profile} onCaptureRequired={vi.fn()} />,
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Review enabling polling" }),
    );
    await waitFor(() =>
      expect(toggle).toHaveBeenCalledExactlyOnceWith(true, 3),
    );
    expect(
      screen.getByText(/App-wide authorized step polling: Disabled/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Resets to disabled on restart/),
    ).toBeInTheDocument();
  });
  it("shows escaped grant data and blocks a consumed step", async () => {
    vi.spyOn(
      window.jobApplyPro.workbench,
      "listScheduledStepGrants",
    ).mockResolvedValue([grant]);
    vi.spyOn(
      window.jobApplyPro.workbench,
      "listScheduledStepReports",
    ).mockResolvedValue([
      {
        grant_id: "grant-1",
        occurrence_id: "due",
        status: "UNCERTAIN",
        submission_attempted: false,
        submission_confirmed: false,
        observed_at: "2026-11-05T00:00:00Z",
      },
    ]);
    const { container } = render(
      <ScheduledStepPanel profileId={profile} onCaptureRequired={vi.fn()} />,
    );
    expect(
      await screen.findByRole("button", { name: "Review & run due step" }),
    ).toBeDisabled();
    expect(container.querySelector("script")).toBeNull();
    expect(
      screen.getByRole("button", { name: "Revoke scheduled grant" }),
    ).toBeEnabled();
  });
  it("marks uncertain outcomes for recapture without retrying", async () => {
    vi.spyOn(
      window.jobApplyPro.workbench,
      "listScheduledStepGrants",
    ).mockResolvedValue([grant]);
    const run = vi
      .spyOn(window.jobApplyPro.workbench, "runScheduledStepDue")
      .mockRejectedValue(new Error("uncertain"));
    const capture = vi.fn();
    render(
      <ScheduledStepPanel profileId={profile} onCaptureRequired={capture} />,
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Review & run due step" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "do not repeat an uncertain step",
    );
    expect(
      screen.getByRole("button", { name: "Review & run due step" }),
    ).toBeDisabled();
    expect(capture).toHaveBeenCalledExactlyOnceWith("run-1");
    expect(run).toHaveBeenCalledExactlyOnceWith(profile, "grant-1", 1);
  });
  it("discards a delayed previous profile list", async () => {
    let finish!: (value: ScheduledStepGrant[]) => void;
    const list = vi
      .spyOn(window.jobApplyPro.workbench, "listScheduledStepGrants")
      .mockReturnValueOnce(
        new Promise((resolve) => {
          finish = resolve;
        }),
      )
      .mockResolvedValue([]);
    const { rerender } = render(
      <ScheduledStepPanel profileId={profile} onCaptureRequired={vi.fn()} />,
    );
    rerender(
      <ScheduledStepPanel profileId="profile-2" onCaptureRequired={vi.fn()} />,
    );
    await waitFor(() => expect(list).toHaveBeenCalledWith("profile-2"));
    await act(async () => finish([grant]));
    expect(
      screen.queryByRole("button", { name: "Review & run due step" }),
    ).not.toBeInTheDocument();
  });
});
