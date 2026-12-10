import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  workflow,
  ready,
  sourceRun,
  targetRun,
  admission,
  binding,
  state,
  openInput,
  bindInput,
} from "../test-fixtures/employer-handoff.js";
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
import { registerEmployerHandoffIpc } from "./employer-handoff-ipc.js";
const client = {
  listWorkflows: vi.fn(),
  getJobReadiness: vi.fn(),
  listSupervisedPortalRuns: vi.fn(),
  getEmployerHandoffState: vi.fn(),
  previewEmployerHandoff: vi.fn(),
  launchEmployerHandoff: vi.fn(),
  previewEmployerBinding: vi.fn(),
  approveEmployerBinding: vi.fn(),
  revokeEmployerBinding: vi.fn(),
};
const frame = {},
  event = {
    sender: { isDestroyed: () => false, mainFrame: frame },
    senderFrame: frame,
  };
function invoke(
  channel = "open-reviewed",
  input: unknown = openInput,
  sender: unknown = event,
) {
  return electron.handlers.get(`employer:${channel}`)!(sender, input);
}
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  electron.owner.mockReturnValue({ isDestroyed: () => false });
  electron.confirm.mockResolvedValue({ response: 0 });
  client.listWorkflows.mockResolvedValue([workflow]);
  client.getJobReadiness.mockResolvedValue(structuredClone(ready));
  client.listSupervisedPortalRuns.mockResolvedValue([sourceRun, targetRun]);
  client.previewEmployerHandoff.mockResolvedValue(structuredClone(admission));
  client.launchEmployerHandoff.mockResolvedValue(targetRun);
  client.getEmployerHandoffState.mockResolvedValue(structuredClone(state));
  client.previewEmployerBinding.mockResolvedValue(structuredClone(binding));
  client.approveEmployerBinding.mockResolvedValue({
    ...binding,
    status: "ACTIVE",
    revision: 2,
  });
  client.revokeEmployerBinding.mockResolvedValue({
    ...binding,
    status: "REVOKED",
    revision: 2,
  });
  registerEmployerHandoffIpc(client);
});
describe("exact native employer review", () => {
  it("defaults launch to Cancel and never contacts destination on cancellation", async () => {
    expect(await invoke()).toBeNull();
    expect(client.launchEmployerHandoff).not.toHaveBeenCalled();
    expect(electron.confirm).toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({
        defaultId: 0,
        cancelId: 0,
        detail: expect.stringContaining(admission.target.origin),
      }),
    );
  });
  it("launches only the backend-derived exact admitted target after native approval", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    expect(await invoke()).toEqual({
      admission: state.admissions[0],
      run: targetRun,
    });
    expect(client.launchEmployerHandoff).toHaveBeenCalledExactlyOnceWith(
      workflow.application_id,
      admission.id,
      {
        expected_review_fingerprint: admission.review_fingerprint,
        approved_target_origin: admission.target.origin,
        confirmation_phrase: "OPEN REVIEWED EMPLOYER DESTINATION",
      },
    );
  });
  it.each([
    null,
    [],
    { ...openInput, url: "https://other.test" },
    { ...openInput, control_key: " apply" },
    { ...openInput, profile_id: "bad value" },
  ])(
    "rejects extra or malformed launch input %j before reads",
    async (input) => {
      await expect(invoke("open-reviewed", input)).rejects.toThrow();
      expect(client.listWorkflows).not.toHaveBeenCalled();
    },
  );
  it("rejects subframes before reads", async () => {
    await expect(
      invoke("open-reviewed", openInput, { ...event, senderFrame: {} }),
    ).rejects.toThrow();
    expect(client.listWorkflows).not.toHaveBeenCalled();
  });
  it.each(["profile_id", "application_id", "workflow_id"])(
    "rejects mismatched current readiness %s",
    async (field) => {
      client.getJobReadiness.mockResolvedValue({ ...ready, [field]: "other" });
      await expect(invoke()).rejects.toThrow();
      expect(client.previewEmployerHandoff).not.toHaveBeenCalled();
    },
  );
  it.each([
    "application_id",
    "profile_id",
    "workflow_id",
    "source_run_id",
    "source_session_id",
    "source_workflow_id",
    "document_version_id",
  ])("rejects mismatched admission context %s", async (field) => {
    client.previewEmployerHandoff.mockResolvedValue({
      ...admission,
      context: { ...admission.context, [field]: "other" },
    });
    await expect(invoke()).rejects.toThrow();
    expect(electron.confirm).not.toHaveBeenCalled();
    expect(client.launchEmployerHandoff).not.toHaveBeenCalled();
  });
  it("does not launch after the desktop window closes during native confirmation", async () => {
    electron.confirm.mockImplementation(async () => {
      electron.owner.mockReturnValue({ isDestroyed: () => true });
      return { response: 1 };
    });
    await expect(invoke()).rejects.toThrow();
    expect(client.launchEmployerHandoff).not.toHaveBeenCalled();
  });
  it("holds repeated clicks while the first native review is pending", async () => {
    let resolve!: (x: { response: number }) => void;
    electron.confirm.mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    const first = invoke();
    await vi.waitFor(() => expect(electron.confirm).toHaveBeenCalledOnce());
    await expect(invoke()).rejects.toThrow(/already open/);
    resolve({ response: 0 });
    expect(await first).toBeNull();
    expect(client.previewEmployerHandoff).toHaveBeenCalledOnce();
  });
  it("does not retry an uncertain launch result", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    client.launchEmployerHandoff.mockRejectedValue(
      new Error("private-token-secret"),
    );
    await expect(invoke()).rejects.toThrow(/No automatic retry/);
    expect(client.launchEmployerHandoff).toHaveBeenCalledOnce();
  });
  it("cancels destination binding without approving", async () => {
    expect(await invoke("bind-reviewed", bindInput)).toBeNull();
    expect(client.approveEmployerBinding).not.toHaveBeenCalled();
  });
  it.each(["employer\u0000spoof", "employer\u009fspoof"])(
    "rejects control characters in reviewed employer identity",
    async (employer) => {
      await expect(
        invoke("bind-reviewed", { ...bindInput, employer }),
      ).rejects.toThrow();
      expect(electron.confirm).not.toHaveBeenCalled();
      expect(client.previewEmployerBinding).not.toHaveBeenCalled();
    },
  );
  it("removes control characters from native employer display text", async () => {
    client.listWorkflows.mockResolvedValue([
      { ...workflow, title: "Engineer\u0000\u009frole" },
    ]);
    expect(await invoke()).toBeNull();
    expect(electron.confirm.mock.calls[0]![1].message).toContain(
      "Engineer  role",
    );
    expect(client.launchEmployerHandoff).not.toHaveBeenCalled();
  });
  it("uses exact backend binding revision/fingerprint for native approval", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    await invoke("bind-reviewed", bindInput);
    expect(client.approveEmployerBinding).toHaveBeenCalledExactlyOnceWith(
      workflow.application_id,
      binding.id,
      {
        expected_revision: 1,
        expected_review_fingerprint: binding.review_fingerprint,
        confirmation_phrase: "BIND REVIEWED EMPLOYER JOB",
      },
    );
    expect(electron.confirm).toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({
        detail: expect.stringContaining("entered manually"),
      }),
    );
  });
  it("rejects altered destination identity before native approval", async () => {
    client.previewEmployerBinding.mockResolvedValue({
      ...binding,
      identity: { ...binding.identity, job_identifier: "other" },
    });
    await expect(invoke("bind-reviewed", bindInput)).rejects.toThrow();
    expect(electron.confirm).not.toHaveBeenCalled();
  });
  it("revoke obtains the current authoritative binding rather than renderer content", async () => {
    client.getEmployerHandoffState.mockResolvedValue({
      ...state,
      bindings: [binding],
    });
    electron.confirm.mockResolvedValue({ response: 1 });
    await invoke("revoke-reviewed", {
      application_id: workflow.application_id,
      profile_id: workflow.profile_id,
      binding_id: binding.id,
      expected_revision: 1,
    });
    expect(client.revokeEmployerBinding).toHaveBeenCalledExactlyOnceWith(
      workflow.application_id,
      binding.id,
      {
        expected_revision: 1,
        confirmation_phrase: "REVOKE EMPLOYER JOB BINDING",
      },
    );
  });
  it("read-only state rejects foreign candidate authority", async () => {
    client.getEmployerHandoffState.mockResolvedValue({
      ...state,
      admissions: [
        {
          ...admission,
          context: { ...admission.context, profile_id: "other" },
        },
      ],
    });
    await expect(
      invoke("state", {
        application_id: workflow.application_id,
        profile_id: workflow.profile_id,
      }),
    ).rejects.toThrow();
  });
});
