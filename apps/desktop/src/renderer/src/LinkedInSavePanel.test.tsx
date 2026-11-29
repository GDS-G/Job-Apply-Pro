import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LinkedInImportResult } from "@job-apply-pro/contracts";
import {
  imported,
  review,
  run,
  workflow,
} from "../../test-fixtures/linkedin-import";
import { LinkedInSavePanel } from "./LinkedInSavePanel";

const onImported = vi.fn();
const props = { review, run, workflow, disabled: false, onImported };
beforeEach(() => {
  vi.restoreAllMocks();
  onImported.mockReset();
});
afterEach(cleanup);
function clickSave() {
  fireEvent.click(
    screen.getByRole("button", { name: "Review & save locally" }),
  );
}
describe("local LinkedIn saved-source handoff", () => {
  it("selects only the exact successful saved application for this candidate", async () => {
    const save = vi
      .spyOn(window.jobApplyPro.workbench, "reviewAndSaveLinkedInJob")
      .mockResolvedValue(imported);
    render(<LinkedInSavePanel {...props} />);
    clickSave();
    await waitFor(() =>
      expect(onImported).toHaveBeenCalledExactlyOnceWith(imported.workflow),
    );
    expect(save).toHaveBeenCalledExactlyOnceWith({
      run_id: run.id,
      workflow_id: workflow.workflow_id,
      profile_id: workflow.profile_id,
      browser_session_id: run.browser_session_id,
      page_fingerprint: review.page_fingerprint,
    });
  });
  it("cancellation leaves the selected workspace unchanged", async () => {
    vi.spyOn(
      window.jobApplyPro.workbench,
      "reviewAndSaveLinkedInJob",
    ).mockResolvedValue(null);
    render(<LinkedInSavePanel {...props} />);
    clickSave();
    expect(
      await screen.findByText("Local save cancelled."),
    ).toBeInTheDocument();
    expect(onImported).not.toHaveBeenCalled();
  });
  it.each(["job_id", "id", "workflow_id", "profile_id"] as const)(
    "refuses mismatched saved application %s",
    async (key) => {
      vi.spyOn(
        window.jobApplyPro.workbench,
        "reviewAndSaveLinkedInJob",
      ).mockResolvedValue({
        ...imported,
        application: { ...imported.application!, [key]: "other" },
      });
      render(<LinkedInSavePanel {...props} />);
      clickSave();
      expect(await screen.findByRole("alert")).toHaveTextContent(
        /did not match/,
      );
      expect(onImported).not.toHaveBeenCalled();
    },
  );
  it("refuses changed posting content even for the same canonical job", async () => {
    vi.spyOn(
      window.jobApplyPro.workbench,
      "reviewAndSaveLinkedInJob",
    ).mockResolvedValue({
      ...imported,
      job: { ...imported.job!, description_hash: "f".repeat(64) },
    });
    render(<LinkedInSavePanel {...props} />);
    clickSave();
    expect(await screen.findByRole("alert")).toHaveTextContent(/did not match/);
    expect(onImported).not.toHaveBeenCalled();
  });
  it.each(["profile", "session", "page", "url", "state", "disabled"])(
    "ignores deferred result after %s admission changes and reverses",
    async (kind) => {
      let finish!: (value: LinkedInImportResult) => void;
      vi.spyOn(
        window.jobApplyPro.workbench,
        "reviewAndSaveLinkedInJob",
      ).mockImplementation(
        () =>
          new Promise((resolve) => {
            finish = resolve;
          }),
      );
      const rendered = render(<LinkedInSavePanel {...props} />);
      clickSave();
      const changed = {
        ...props,
        ...(kind === "profile"
          ? { workflow: { ...workflow, profile_id: "other" } }
          : {}),
        ...(kind === "session"
          ? { run: { ...run, browser_session_id: "other" } }
          : {}),
        ...(kind === "page"
          ? { run: { ...run, page_fingerprint: "f".repeat(32) } }
          : {}),
        ...(kind === "url"
          ? {
              run: {
                ...run,
                current_url: "https://www.linkedin.com/jobs/view/999",
              },
            }
          : {}),
        ...(kind === "state"
          ? { run: { ...run, state: "STOPPED" as const } }
          : {}),
        ...(kind === "disabled" ? { disabled: true } : {}),
      };
      rendered.rerender(<LinkedInSavePanel {...changed} />);
      rendered.rerender(<LinkedInSavePanel {...props} />);
      await act(async () => {
        finish(imported);
      });
      expect(onImported).not.toHaveBeenCalled();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    },
  );
  it("ignores a completed result after the panel unmounts", async () => {
    let finish!: (value: LinkedInImportResult) => void;
    vi.spyOn(
      window.jobApplyPro.workbench,
      "reviewAndSaveLinkedInJob",
    ).mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    const rendered = render(<LinkedInSavePanel {...props} />);
    clickSave();
    rendered.unmount();
    await act(async () => {
      finish(imported);
    });
    expect(onImported).not.toHaveBeenCalled();
  });
  it("does not admit a capture associated with another selected workflow", () => {
    const save = vi.spyOn(
      window.jobApplyPro.workbench,
      "reviewAndSaveLinkedInJob",
    );
    render(
      <LinkedInSavePanel
        {...props}
        workflow={{ ...workflow, workflow_id: "other" }}
      />,
    );
    expect(
      screen.getByRole("button", { name: "Review & save locally" }),
    ).toBeDisabled();
    clickSave();
    expect(save).not.toHaveBeenCalled();
  });
});
