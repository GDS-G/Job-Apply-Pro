import type { IpcMainInvokeEvent } from "electron";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type {
  ApplicationFieldBinding,
  ApplicationFieldExecution,
  FullApplicationAssessment,
  FullApplicationStepApproval,
} from "@job-apply-pro/contracts";
import { registerFullApplicationFieldIpc } from "./full-application-field-ipc.js";
import {
  validateStepApproval,
  requireStepResult,
} from "./full-application-step.js";
import { BackendClient } from "./backend-client.js";
type Handler = (
  event: IpcMainInvokeEvent,
  ...args: unknown[]
) => Promise<unknown>;
const { handlers, dialog } = vi.hoisted(() => ({
  handlers: new Map<string, Handler>(),
  dialog: vi.fn(),
}));
vi.mock("electron", () => ({
  ipcMain: {
    handle: (name: string, handler: Handler) => handlers.set(name, handler),
  },
  BrowserWindow: { fromWebContents: () => ({ isDestroyed: () => false }) },
  dialog: { showMessageBox: dialog },
}));
const runId = "6f3cf568-ec3b-4d8c-bccb-49ca1db4bb35";
const page = "a".repeat(32),
  hash = "b".repeat(64);
const plan = {
  supported: true,
  execution_authorized: false,
  portal: "LINKEDIN",
  page_fingerprint: page,
  review_fingerprint: hash,
  controls: [{ control_key: "name", action: "REVIEW_FIELD" }],
} as FullApplicationAssessment;
const binding = {
  id: "binding-1",
  application_id: "app-1",
  control_key: "name",
  page_fingerprint: page,
  portal: "LINKEDIN",
  binding_source: "USER_CONFIRMED",
  answer_revision: 1,
} as ApplicationFieldBinding;
const execution = {
  verified: true,
  error: null,
  application_id: "app-1",
  binding_id: binding.id,
  supervised_run_id: runId,
  control_key: "name",
  page_fingerprint_before: page,
} as ApplicationFieldExecution;
const approval: FullApplicationStepApproval = {
  application_id: "app-1",
  run_id: runId,
  control_key: "name",
  action: "REVIEW_FIELD",
  review_page_fingerprint: page,
  plan_review_fingerprint: hash,
  field_approval: {
    binding_id: binding.id,
    review_page_fingerprint: page,
    greenhouse_form_review_fingerprint: null,
    confirmation_phrase: "EXECUTE APPROVED FIELD",
  },
};
const result = {
  ...approval,
  field_execution: execution,
  run: null,
  operation_verified: true,
  capture_required: true as const,
  notice: "Recapture",
};
const client = {
  listApplicationFieldBindings: vi.fn(),
  previewFullApplication: vi.fn(),
  executeFullApplicationStep: vi.fn(),
  getScheduledStepContext: vi.fn(),
  createScheduledStepGrant: vi.fn(),
};
const frame = {};
const event = {
  sender: { isDestroyed: () => false, mainFrame: frame },
  senderFrame: frame,
} as unknown as IpcMainInvokeEvent;
const invoke = (...args: unknown[]) =>
  handlers.get("portals:execute-application-field")!(event, ...args);
const args = [runId, binding.id, page, null, "app-1", "name"];
beforeEach(() => {
  vi.unstubAllGlobals();
  dialog.mockReset().mockResolvedValue({ response: 0 });
  client.listApplicationFieldBindings.mockReset().mockResolvedValue([binding]);
  client.previewFullApplication.mockReset().mockResolvedValue(plan);
  client.executeFullApplicationStep.mockReset().mockResolvedValue(result);
  registerFullApplicationFieldIpc(client);
});
describe("one explicitly reviewed full application step", () => {
  it("does not execute on cancel and preserves exact confirmation after approval", async () => {
    expect(await invoke(...args)).toBeNull();
    expect(client.executeFullApplicationStep).not.toHaveBeenCalled();
    expect(dialog).toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({
        defaultId: 0,
        cancelId: 0,
        detail: expect.stringContaining(hash),
      }),
    );
    dialog.mockResolvedValue({ response: 1 });
    expect(await invoke(...args)).toEqual(execution);
    expect(client.executeFullApplicationStep).toHaveBeenCalledExactlyOnceWith(
      approval,
    );
  });
  it.each(["binding", "page", "action", "unsupported"])(
    "rejects changed %s before confirmation",
    async (kind) => {
      if (kind === "binding")
        client.listApplicationFieldBindings.mockResolvedValue([
          { ...binding, application_id: "other" },
        ]);
      else
        client.previewFullApplication.mockResolvedValue({
          ...plan,
          ...(kind === "page"
            ? { page_fingerprint: "wrong" }
            : kind === "unsupported"
              ? { supported: false }
              : {
                  controls: [
                    { control_key: "name", action: "FINAL_SUBMISSION_GATE" },
                  ],
                }),
        });
      await expect(invoke(...args)).rejects.toThrow();
      expect(dialog).not.toHaveBeenCalled();
      expect(client.executeFullApplicationStep).not.toHaveBeenCalled();
    },
  );
  it("rejects extra arguments and malformed IDs before any review", async () => {
    await expect(invoke(...args, "extra")).rejects.toThrow(TypeError);
    await expect(invoke("../run", ...args.slice(1))).rejects.toThrow(TypeError);
    expect(client.listApplicationFieldBindings).not.toHaveBeenCalled();
  });
  it("blocks concurrent review requests for the same run", async () => {
    let resolve!: (value: { response: number }) => void;
    dialog.mockReturnValueOnce(
      new Promise((done) => {
        resolve = done;
      }),
    );
    const first = invoke(...args);
    await vi.waitFor(() => expect(dialog).toHaveBeenCalledOnce());
    await expect(invoke(...args)).rejects.toThrow("already being reviewed");
    resolve({ response: 0 });
    await first;
    expect(client.executeFullApplicationStep).not.toHaveBeenCalled();
  });
  it("never retries an uncertain operation", async () => {
    dialog.mockResolvedValue({ response: 1 });
    client.executeFullApplicationStep.mockRejectedValue(new Error("Uncertain"));
    await expect(invoke(...args)).rejects.toThrow("Uncertain");
    expect(client.executeFullApplicationStep).toHaveBeenCalledTimes(1);
  });
  it.each([
    { action: "FINAL_SUBMISSION_GATE" },
    { field_approval: null },
    { greenhouse_approval: {} },
    { unexpected: true },
    { run_id: "../run" },
    {
      field_approval: {
        ...approval.field_approval,
        confirmation_phrase: "YES",
      },
    },
    {
      field_approval: {
        ...approval.field_approval,
        review_page_fingerprint: "c".repeat(32),
      },
    },
    { field_approval: { ...approval.field_approval, extra: true } },
  ])("rejects unsupported or mixed approval %j", (change) => {
    expect(() => validateStepApproval({ ...approval, ...change })).toThrow();
  });
  it("checks result scope and recapture requirement", () => {
    expect(() => requireStepResult(result, approval)).not.toThrow();
    expect(() =>
      requireStepResult({ ...result, operation_verified: false }, approval),
    ).toThrow("not verified");
    expect(() =>
      requireStepResult({ ...result, application_id: "other" }, approval),
    ).toThrow();
    expect(() =>
      requireStepResult(
        { ...result, field_execution: { ...execution, binding_id: "other" } },
        approval,
      ),
    ).toThrow();
  });
  it("posts one authenticated request with the exact existing approval", async () => {
    const fetcher = vi.fn(async () => ({ ok: true, json: async () => result }));
    vi.stubGlobal("fetch", fetcher);
    await new BackendClient(
      "http://127.0.0.1:8765/api/v1",
      "fixture",
    ).executeFullApplicationStep(approval);
    expect(fetcher).toHaveBeenCalledExactlyOnceWith(
      "http://127.0.0.1:8765/api/v1/applications/app-1/job-review/full-application/step",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify(approval),
        headers: expect.objectContaining({
          "X-Job-Apply-Pro-Token": "fixture",
        }),
      }),
    );
  });
});
