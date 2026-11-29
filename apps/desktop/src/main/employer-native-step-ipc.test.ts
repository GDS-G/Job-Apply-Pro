import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  activeBinding,
  employerState,
  nativeInput,
  nativePlan,
  nativeResult,
  approval,
  ready,
  workflow,
  targetRun,
} from "../test-fixtures/employer-native-step.js";
const electron = vi.hoisted(() => ({
  handlers: new Map<string, (...args: unknown[]) => Promise<unknown>>(),
  confirm: vi.fn(),
  owner: vi.fn(),
}));
vi.mock("electron", () => ({
  ipcMain: {
    handle: (name: string, handler: (...args: unknown[]) => Promise<unknown>) =>
      electron.handlers.set(name, handler),
  },
  dialog: { showMessageBox: electron.confirm },
  BrowserWindow: { fromWebContents: electron.owner },
}));
import { registerEmployerNativeStepIpc } from "./employer-native-step-ipc.js";
import {
  requireStepResult,
  validateStepApproval,
} from "./full-application-step.js";
const client = {
  listWorkflows: vi.fn(),
  getJobReadiness: vi.fn(),
  listSupervisedPortalRuns: vi.fn(),
  getEmployerHandoffState: vi.fn(),
  previewFullApplication: vi.fn(),
  executeFullApplicationStep: vi.fn(),
};
const frame = {},
  event = {
    sender: { isDestroyed: () => false, mainFrame: frame },
    senderFrame: frame,
  };
const invoke = (value: unknown = nativeInput, sender: unknown = event) =>
  electron.handlers.get("employer:execute-step-reviewed")!(sender, value);
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  electron.owner.mockReturnValue({ isDestroyed: () => false });
  electron.confirm.mockResolvedValue({ response: 0 });
  client.listWorkflows.mockResolvedValue([workflow]);
  client.getJobReadiness.mockResolvedValue(structuredClone(ready));
  client.listSupervisedPortalRuns.mockResolvedValue([targetRun]);
  client.getEmployerHandoffState.mockResolvedValue(
    structuredClone(employerState),
  );
  client.previewFullApplication.mockResolvedValue(structuredClone(nativePlan));
  client.executeFullApplicationStep.mockResolvedValue(nativeResult());
  registerEmployerNativeStepIpc(client);
});
describe("native employer form operations", () => {
  it("defaults Cancel and shows exact destination, document version and hash", async () => {
    expect(await invoke()).toBeNull();
    expect(client.executeFullApplicationStep).not.toHaveBeenCalled();
    expect(electron.confirm).toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({
        defaultId: 0,
        cancelId: 0,
        detail: expect.stringContaining(activeBinding.context.document_sha256),
      }),
    );
    expect(electron.confirm.mock.calls[0]![1].detail).toContain(
      activeBinding.destination_origin,
    );
    expect(electron.confirm.mock.calls[0]![1].detail).toContain(
      activeBinding.context.document_version_id,
    );
  });
  it("constructs exact employer approval only after native confirmation and fresh recheck", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    expect(await invoke()).toEqual(nativeResult());
    expect(client.executeFullApplicationStep).toHaveBeenCalledExactlyOnceWith(
      approval(),
    );
    expect(client.getEmployerHandoffState).toHaveBeenCalledTimes(2);
  });
  it("permits verified Next with explicit rebind hold and no document approval", async () => {
    const input = {
      ...nativeInput,
      control_key: "next",
      action: "REVIEW_NAVIGATION" as const,
    };
    const result = nativeResult(input);
    electron.confirm.mockResolvedValue({ response: 1 });
    client.executeFullApplicationStep.mockResolvedValue(result);
    expect(await invoke(input)).toEqual(result);
    expect(client.executeFullApplicationStep).toHaveBeenCalledExactlyOnceWith(
      approval(input),
    );
  });
  it.each([
    null,
    [],
    { ...nativeInput, approved: true },
    { ...nativeInput, confirmation_phrase: "EXECUTE REVIEWED EMPLOYER STEP" },
    { ...nativeInput, document_sha256: "a".repeat(64) },
    { ...nativeInput, action: "FINAL_SUBMISSION_GATE" },
    { ...nativeInput, binding_revision: 0 },
    { ...nativeInput, request_id: "bad" },
  ])("rejects malformed/extra renderer authority %j", async (input) => {
    await expect(invoke(input)).rejects.toThrow();
    expect(client.listWorkflows).not.toHaveBeenCalled();
  });
  it("rejects subframe before reads", async () => {
    await expect(
      invoke(nativeInput, { ...event, senderFrame: {} }),
    ).rejects.toThrow();
    expect(client.listWorkflows).not.toHaveBeenCalled();
  });
  it.each([
    "revision",
    "status",
    "run_id",
    "browser_session_id",
    "destination_origin",
  ])("rejects changed binding %s before native review", async (field) => {
    client.getEmployerHandoffState.mockResolvedValue({
      ...employerState,
      bindings: [
        { ...activeBinding, [field]: field === "revision" ? 3 : "other" },
      ],
    });
    await expect(invoke()).rejects.toThrow();
    expect(electron.confirm).not.toHaveBeenCalled();
  });
  it("rejects selected resume changes while dialog is open", async () => {
    electron.confirm.mockImplementation(async () => {
      client.getJobReadiness.mockResolvedValue({
        ...ready,
        selection_review: {
          ...ready.selection_review,
          document_version_id: "other",
        },
      });
      return { response: 1 };
    });
    await expect(invoke()).rejects.toThrow();
    expect(client.executeFullApplicationStep).not.toHaveBeenCalled();
  });
  it("rejects changed candidate display or identity facts during review", async () => {
    electron.confirm.mockImplementation(async () => {
      client.listWorkflows.mockResolvedValue([
        { ...workflow, candidate_display_name: "Different candidate" },
      ]);
      return { response: 1 };
    });
    await expect(invoke()).rejects.toThrow();
    expect(client.executeFullApplicationStep).not.toHaveBeenCalled();
  });
  it("rejects legal hold or stale exact plan", async () => {
    client.previewFullApplication.mockResolvedValue({
      ...nativePlan,
      ready_to_advance: false,
    });
    await expect(
      invoke({
        ...nativeInput,
        control_key: "next",
        action: "REVIEW_NAVIGATION",
      }),
    ).rejects.toThrow();
    expect(electron.confirm).not.toHaveBeenCalled();
  });
  it("rejects window closed while modal is open", async () => {
    electron.confirm.mockImplementation(async () => {
      electron.owner.mockReturnValue({ isDestroyed: () => true });
      return { response: 1 };
    });
    await expect(invoke()).rejects.toThrow();
    expect(client.executeFullApplicationStep).not.toHaveBeenCalled();
  });
  it("cancels on same renderer request before dispatch", async () => {
    electron.confirm.mockImplementation(async () => {
      await electron.handlers.get("employer:cancel-step-review")!(
        event,
        nativeInput.request_id,
      );
      return { response: 1 };
    });
    expect(await invoke()).toBeNull();
    expect(client.executeFullApplicationStep).not.toHaveBeenCalled();
  });
  it("does not let another renderer cancel the review", async () => {
    const otherFrame = {},
      other = {
        sender: { mainFrame: otherFrame, isDestroyed: () => false },
        senderFrame: otherFrame,
      };
    electron.confirm.mockImplementation(async () => {
      await electron.handlers.get("employer:cancel-step-review")!(
        other,
        nativeInput.request_id,
      );
      return { response: 1 };
    });
    expect(await invoke()).toEqual(nativeResult());
  });
  it("blocks repeated clicks and shared same-run review", async () => {
    let resolve!: (v: { response: number }) => void;
    electron.confirm.mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    const pending = invoke();
    await vi.waitFor(() => expect(electron.confirm).toHaveBeenCalledOnce());
    await expect(invoke()).rejects.toThrow();
    await expect(
      invoke({
        ...nativeInput,
        request_id: "22a25865-f812-4c6b-a186-6c3ea186b01e",
      }),
    ).rejects.toThrow();
    resolve({ response: 0 });
    await pending;
    expect(client.executeFullApplicationStep).not.toHaveBeenCalled();
  });
  it("redacts uncertain backend errors without retry", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    client.executeFullApplicationStep.mockRejectedValue(
      new Error("secret private token"),
    );
    await expect(invoke()).rejects.toThrow(/No automatic retry/);
    expect(client.executeFullApplicationStep).toHaveBeenCalledOnce();
  });
  it.each([
    "browser_session_id",
    "action_kind",
    "verification_kind",
    "control_key",
    "before_fingerprint",
    "verified",
    "error",
  ])("holds mismatched exact effect %s", async (field) => {
    const result = nativeResult();
    client.executeFullApplicationStep.mockResolvedValue({
      ...result,
      native_execution: {
        ...result.native_execution,
        [field]: field === "verified" ? false : "other",
      },
    });
    electron.confirm.mockResolvedValue({ response: 1 });
    await expect(invoke()).rejects.toThrow(/do not repeat/);
    expect(client.executeFullApplicationStep).toHaveBeenCalledOnce();
  });
  it("accepts exact verified continuation and rejects changed job identity", async () => {
    const input = {
      ...nativeInput,
      control_key: "next",
      action: "REVIEW_NAVIGATION" as const,
    };
    const result = nativeResult(input);
    const continuation = {
      ...activeBinding,
      revision: 3,
      observation_sequence: activeBinding.observation_sequence + 1,
      page_fingerprint: result.native_execution!.after_fingerprint,
      destination_url_fingerprint: "9".repeat(64),
      continuation: {
        prior_revision: 2,
        browser_action_id: result.native_execution!.browser_action_id,
        action_fingerprint: "8".repeat(64),
        from_url_fingerprint: activeBinding.destination_url_fingerprint,
        from_page_fingerprint: input.review_page_fingerprint,
      },
    };
    electron.confirm.mockResolvedValue({ response: 1 });
    client.executeFullApplicationStep.mockResolvedValue({
      ...result,
      continuation_binding: continuation,
      binding_review_required: false,
    });
    expect(await invoke(input)).toHaveProperty(
      "continuation_binding.revision",
      3,
    );
    client.executeFullApplicationStep.mockResolvedValue({
      ...result,
      continuation_binding: {
        ...continuation,
        identity: { ...continuation.identity, title: "Different job" },
      },
      binding_review_required: false,
    });
    await expect(invoke(input)).rejects.toThrow(/do not repeat/);
  });
  it("rejects private raw action fields in native effect", () => {
    const r = nativeResult();
    expect(() =>
      requireStepResult(
        {
          ...r,
          native_execution: { ...r.native_execution!, path: "private" },
        } as typeof r,
        approval(),
      ),
    ).toThrow();
  });
  it("rejects mixed variants and navigation documents", () => {
    const a = approval();
    expect(() =>
      validateStepApproval({ ...a, greenhouse_approval: {} }),
    ).toThrow();
    expect(() =>
      validateStepApproval({ ...a, action: "REVIEW_NAVIGATION" }),
    ).toThrow();
    expect(() =>
      validateStepApproval({ ...a, action: "REVIEW_FIELD" }),
    ).toThrow();
  });
});
