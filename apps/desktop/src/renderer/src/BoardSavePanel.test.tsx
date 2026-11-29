import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { BoardImportResult } from "@job-apply-pro/contracts";
import {
  boardFixture,
  boards,
  workflow,
} from "../../test-fixtures/board-import";
import { BoardSavePanel } from "./BoardSavePanel";

const { imported, review, run } = boardFixture();
const onImported = vi.fn();
const props = { review, run, workflow, disabled: false, onImported };
beforeEach(() => {
  vi.restoreAllMocks();
  onImported.mockReset();
});
afterEach(cleanup);
function clickSave() {
  fireEvent.click(
    screen.getByRole("button", { name: "Review & save board job locally" }),
  );
}
describe("local board saved-source handoff", () => {
  it("selects only the exact successful saved application for this candidate", async () => {
    const save = vi
      .spyOn(window.jobApplyPro.workbench, "reviewAndSaveBoardJob")
      .mockResolvedValue(imported);
    render(<BoardSavePanel {...props} />);
    clickSave();
    await waitFor(() =>
      expect(onImported).toHaveBeenCalledExactlyOnceWith(imported.workflow),
    );
    expect(save).toHaveBeenCalledExactlyOnceWith({
      run_id: run.id,
      workflow_id: workflow.workflow_id,
      profile_id: workflow.profile_id,
      browser_session_id: run.browser_session_id,
      page_fingerprint: review.assessment.page_fingerprint,
    });
  });
  it("cancellation leaves the selected workspace unchanged", async () => {
    vi.spyOn(
      window.jobApplyPro.workbench,
      "reviewAndSaveBoardJob",
    ).mockResolvedValue(null);
    render(<BoardSavePanel {...props} />);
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
        "reviewAndSaveBoardJob",
      ).mockResolvedValue({
        ...imported,
        application: { ...imported.application!, [key]: "other" },
      });
      render(<BoardSavePanel {...props} />);
      clickSave();
      expect(await screen.findByRole("alert")).toHaveTextContent(
        /could not be confirmed/,
      );
      expect(onImported).not.toHaveBeenCalled();
    },
  );
  it("refuses changed posting content even for the same canonical job", async () => {
    vi.spyOn(
      window.jobApplyPro.workbench,
      "reviewAndSaveBoardJob",
    ).mockResolvedValue({
      ...imported,
      job: { ...imported.job!, employer: "Other employer" },
    });
    render(<BoardSavePanel {...props} />);
    clickSave();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /could not be confirmed/,
    );
    expect(onImported).not.toHaveBeenCalled();
  });
  it.each(["profile", "session", "page", "url", "state", "disabled"])(
    "ignores deferred result after %s admission changes and reverses",
    async (kind) => {
      let finish!: (value: BoardImportResult) => void;
      vi.spyOn(
        window.jobApplyPro.workbench,
        "reviewAndSaveBoardJob",
      ).mockImplementation(
        () =>
          new Promise((resolve) => {
            finish = resolve;
          }),
      );
      const rendered = render(<BoardSavePanel {...props} />);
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
      rendered.rerender(<BoardSavePanel {...changed} />);
      rendered.rerender(<BoardSavePanel {...props} />);
      await act(async () => {
        finish(imported);
      });
      expect(onImported).not.toHaveBeenCalled();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    },
  );
  it("ignores a completed result after the panel unmounts", async () => {
    let finish!: (value: BoardImportResult) => void;
    vi.spyOn(
      window.jobApplyPro.workbench,
      "reviewAndSaveBoardJob",
    ).mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    const rendered = render(<BoardSavePanel {...props} />);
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
      "reviewAndSaveBoardJob",
    );
    render(
      <BoardSavePanel
        {...props}
        workflow={{ ...workflow, workflow_id: "other" }}
      />,
    );
    expect(
      screen.getByRole("button", { name: "Review & save board job locally" }),
    ).toBeDisabled();
    clickSave();
    expect(save).not.toHaveBeenCalled();
  });
});

describe("all configured board saves", () => {
  it.each(boards)(
    "saves %s and selects only that returned workspace",
    async (portal) => {
      const fixture = boardFixture(portal);
      vi.spyOn(
        window.jobApplyPro.workbench,
        "reviewAndSaveBoardJob",
      ).mockResolvedValue(fixture.imported);
      render(
        <BoardSavePanel {...props} review={fixture.review} run={fixture.run} />,
      );
      clickSave();
      await waitFor(() =>
        expect(onImported).toHaveBeenCalledExactlyOnceWith(
          fixture.imported.workflow,
        ),
      );
    },
  );
  it("does not save during a login or other real intervention", () => {
    const save = vi.spyOn(
      window.jobApplyPro.workbench,
      "reviewAndSaveBoardJob",
    );
    render(
      <BoardSavePanel
        {...props}
        run={{ ...run, intervention_reasons: ["LOGIN"] }}
      />,
    );
    clickSave();
    expect(save).not.toHaveBeenCalled();
  });
  it("shows stale capture without switching workspace", async () => {
    vi.spyOn(
      window.jobApplyPro.workbench,
      "reviewAndSaveBoardJob",
    ).mockResolvedValue({
      ...imported,
      outcome: "STALE_REVIEW",
      application: null,
      job: null,
      workflow: null,
    });
    render(<BoardSavePanel {...props} />);
    clickSave();
    expect(await screen.findByRole("status")).toHaveTextContent(
      /posting changed/,
    );
    expect(onImported).not.toHaveBeenCalled();
  });
});
