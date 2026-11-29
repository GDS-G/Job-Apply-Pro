import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  activeBinding,
  employerState,
  nativePlan,
  nativeResult,
  workflow,
  targetRun,
} from "../../test-fixtures/employer-native-step";
import { EmployerNativeStepControls } from "./EmployerNativeStepControls";
const props = { plan: nativePlan, run: targetRun, workflow, disabled: false };
const workbench = window.jobApplyPro.workbench;
const uploadButton = () =>
  screen.getByRole("button", { name: "Review document attachment: Resume" });
beforeEach(() => {
  vi.spyOn(workbench, "getEmployerHandoffState").mockResolvedValue(
    structuredClone(employerState),
  );
  vi.spyOn(workbench, "reviewAndExecuteEmployerStep").mockResolvedValue(
    nativeResult(),
  );
  vi.spyOn(workbench, "cancelEmployerStepReview").mockResolvedValue();
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
async function ready() {
  await vi.waitFor(() => expect(uploadButton()).toBeEnabled());
}
describe("employer native step controls", () => {
  it("requires bound exact current application and exposes no submit action", async () => {
    render(<EmployerNativeStepControls {...props} />);
    await ready();
    expect(screen.getByText(/Selected document version/)).toHaveTextContent(
      activeBinding.context.document_version_id,
    );
    expect(
      screen.queryByRole("button", { name: /Submit application/ }),
    ).toBeNull();
    fireEvent.click(uploadButton());
    expect(
      await screen.findByText(/Exact document attachment verified/),
    ).toHaveTextContent(/Employer acceptance is not confirmed/);
    expect(uploadButton()).toBeDisabled();
    expect(workbench.reviewAndExecuteEmployerStep).toHaveBeenCalledOnce();
    const sent = vi.mocked(workbench.reviewAndExecuteEmployerStep).mock
      .calls[0]![0];
    expect(sent.binding_id).toBe(activeBinding.id);
    expect(sent.binding_revision).toBe(activeBinding.revision);
    expect(sent).not.toHaveProperty("confirmation_phrase");
    expect(sent).not.toHaveProperty("document_sha256");
    expect(sent).not.toHaveProperty("approved");
  });
  it("does not enable unbound or other-session actions", async () => {
    vi.mocked(workbench.getEmployerHandoffState).mockResolvedValue({
      ...employerState,
      bindings: [{ ...activeBinding, browser_session_id: "other" }],
    });
    render(<EmployerNativeStepControls {...props} />);
    await screen.findByText(/Bind the current employer job/);
    expect(uploadButton()).toBeDisabled();
  });
  it("preserves cancellation without marking execution", async () => {
    vi.mocked(workbench.reviewAndExecuteEmployerStep).mockResolvedValue(null);
    render(<EmployerNativeStepControls {...props} />);
    await ready();
    fireEvent.click(uploadButton());
    await screen.findByText(/Review cancelled/);
    expect(uploadButton()).toBeEnabled();
  });
  it("holds uncertainty without rendering private backend errors or retrying", async () => {
    vi.mocked(workbench.reviewAndExecuteEmployerStep).mockRejectedValue(
      new Error("private-url-token"),
    );
    render(<EmployerNativeStepControls {...props} />);
    await ready();
    fireEvent.click(uploadButton());
    await screen.findByText(/Operation outcome needs review/);
    expect(uploadButton()).toBeDisabled();
    expect(screen.queryByText(/private-url-token/)).toBeNull();
    expect(workbench.reviewAndExecuteEmployerStep).toHaveBeenCalledOnce();
  });
  it("holds a malformed effect instead of claiming verification", async () => {
    const r = nativeResult();
    vi.mocked(workbench.reviewAndExecuteEmployerStep).mockResolvedValue({
      ...r,
      native_execution: { ...r.native_execution!, browser_session_id: "other" },
    });
    render(<EmployerNativeStepControls {...props} />);
    await ready();
    fireEvent.click(uploadButton());
    await screen.findByText(/Operation outcome needs review/);
    expect(uploadButton()).toBeDisabled();
  });
  it("blocks Next while the exact plan has unresolved requirements", async () => {
    render(
      <EmployerNativeStepControls
        {...props}
        plan={{ ...nativePlan, ready_to_advance: false }}
      />,
    );
    await ready();
    expect(
      screen.getByRole("button", { name: "Review Next step: Next" }),
    ).toBeDisabled();
  });
  it("reports a verified Next with required rebind hold", async () => {
    vi.mocked(workbench.reviewAndExecuteEmployerStep).mockImplementation(
      async (i) => nativeResult(i),
    );
    render(<EmployerNativeStepControls {...props} />);
    await ready();
    fireEvent.click(
      screen.getByRole("button", { name: "Review Next step: Next" }),
    );
    await screen.findByText(/Review the employer job binding again/);
    expect(uploadButton()).toBeDisabled();
  });
  it("blocks repeated clicks while native modal is pending and sends explicit Cancel", async () => {
    let resolve!: (v: null) => void;
    vi.mocked(workbench.reviewAndExecuteEmployerStep).mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    render(<EmployerNativeStepControls {...props} />);
    await ready();
    fireEvent.click(uploadButton());
    fireEvent.click(uploadButton());
    expect(workbench.reviewAndExecuteEmployerStep).toHaveBeenCalledOnce();
    fireEvent.click(
      screen.getByRole("button", { name: "Cancel pending review" }),
    );
    expect(workbench.cancelEmployerStepReview).toHaveBeenCalledWith(
      vi.mocked(workbench.reviewAndExecuteEmployerStep).mock.calls[0]![0]
        .request_id,
    );
    await act(async () => resolve(null));
    await screen.findByText(/Review cancelled/);
  });
  it.each([
    "profile",
    "application",
    "session",
    "page",
    "plan",
    "disabled",
    "unmount",
  ])(
    "cancels outstanding native approval after %s changes and discards stale result",
    async (change) => {
      let resolve!: (v: ReturnType<typeof nativeResult>) => void;
      vi.mocked(workbench.reviewAndExecuteEmployerStep).mockReturnValue(
        new Promise((r) => {
          resolve = r;
        }),
      );
      const view = render(<EmployerNativeStepControls {...props} />);
      await ready();
      fireEvent.click(uploadButton());
      if (change === "unmount") view.unmount();
      else
        view.rerender(
          <EmployerNativeStepControls
            {...props}
            disabled={change === "disabled"}
            workflow={{
              ...workflow,
              ...(change === "profile"
                ? { profile_id: "other" }
                : change === "application"
                  ? { application_id: "other" }
                  : {}),
            }}
            run={{
              ...targetRun,
              ...(change === "session"
                ? { browser_session_id: "other" }
                : change === "page"
                  ? { page_fingerprint: "f".repeat(32) }
                  : {}),
            }}
            plan={
              change === "plan"
                ? { ...nativePlan, review_fingerprint: "e".repeat(64) }
                : nativePlan
            }
          />,
        );
      expect(workbench.cancelEmployerStepReview).toHaveBeenCalledWith(
        vi.mocked(workbench.reviewAndExecuteEmployerStep).mock.calls[0]![0]
          .request_id,
      );
      await act(async () => resolve(nativeResult()));
      expect(
        screen.queryByText(/Exact document attachment verified/),
      ).toBeNull();
    },
  );
});
