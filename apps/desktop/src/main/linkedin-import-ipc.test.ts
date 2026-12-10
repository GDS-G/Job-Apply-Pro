import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  imported,
  input,
  savedSource,
  workflow,
} from "../test-fixtures/linkedin-import.js";

const electron = vi.hoisted(() => ({
  handlers: new Map<string, (...args: unknown[]) => Promise<unknown>>(),
  confirm: vi.fn(),
}));
vi.mock("electron", () => ({
  ipcMain: {
    handle: (name: string, handler: (...args: unknown[]) => Promise<unknown>) =>
      electron.handlers.set(name, handler),
  },
  dialog: { showMessageBox: electron.confirm },
}));
import { registerLinkedInImportIpc } from "./linkedin-import-ipc.js";

const client = {
  listWorkflows: vi.fn(),
  reviewLinkedInSavedSource: vi.fn(),
  importLinkedInJob: vi.fn(),
};
function invoke(value: unknown = input) {
  return electron.handlers.get("discovery:linkedin-save-reviewed")!({}, value);
}
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  client.listWorkflows.mockResolvedValue([workflow]);
  client.reviewLinkedInSavedSource.mockResolvedValue(
    structuredClone(savedSource),
  );
  client.importLinkedInJob.mockResolvedValue(structuredClone(imported));
  electron.confirm.mockResolvedValue({ response: 0 });
  registerLinkedInImportIpc(client);
});
describe("reviewed LinkedIn local save", () => {
  it("defaults native confirmation to Cancel and makes no import on cancellation", async () => {
    expect(await invoke()).toBeNull();
    expect(electron.confirm).toHaveBeenCalledWith(
      expect.objectContaining({
        defaultId: 0,
        cancelId: 0,
        buttons: ["Cancel", "Save locally"],
        detail: expect.stringContaining("Fixture Candidate"),
      }),
    );
    expect(client.importLinkedInJob).not.toHaveBeenCalled();
  });
  it("imports only backend-derived content after exact capture confirmation", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    expect(await invoke()).toEqual(imported);
    const { run_id, ...capture } = input;
    expect(client.importLinkedInJob).toHaveBeenCalledExactlyOnceWith(run_id, {
      ...capture,
      content_fingerprint: savedSource.content_fingerprint,
    });
  });
  it.each([
    null,
    [],
    { ...input, description: "forged" },
    { ...input, content_fingerprint: "f".repeat(64) },
    { ...input, run_id: "not-a-uuid" },
    { ...input, page_fingerprint: "a".repeat(64) },
    { ...input, workflow_id: "workflow\u0000injection" },
    { ...input, workflow_id: "workflow\u009finjection" },
  ])(
    "rejects malformed/extra input before reads or mutation: %j",
    async (value) => {
      await expect(invoke(value)).rejects.toThrow();
      expect(client.listWorkflows).not.toHaveBeenCalled();
      expect(client.reviewLinkedInSavedSource).not.toHaveBeenCalled();
      expect(client.importLinkedInJob).not.toHaveBeenCalled();
    },
  );
  it("refuses a different profile before browser preview", async () => {
    client.listWorkflows.mockResolvedValue([
      { ...workflow, profile_id: "other" },
    ]);
    await expect(invoke()).rejects.toThrow(/could not be confirmed/);
    expect(client.reviewLinkedInSavedSource).not.toHaveBeenCalled();
    expect(electron.confirm).not.toHaveBeenCalled();
  });
  it.each([
    "run_id",
    "workflow_id",
    "browser_session_id",
    "page_fingerprint",
  ] as const)("refuses stale capture %s before dialog/import", async (key) => {
    client.reviewLinkedInSavedSource.mockResolvedValue({
      ...savedSource,
      capture: { ...savedSource.capture, [key]: "other" },
    });
    await expect(invoke()).rejects.toThrow(/could not be confirmed/);
    expect(electron.confirm).not.toHaveBeenCalled();
    expect(client.importLinkedInJob).not.toHaveBeenCalled();
  });
  it.each(["job_id", "id", "workflow_id", "profile_id"] as const)(
    "rejects result application mismatch %s",
    async (key) => {
      electron.confirm.mockResolvedValue({ response: 1 });
      client.importLinkedInJob.mockResolvedValue({
        ...imported,
        application: { ...imported.application!, [key]: "other" },
      });
      await expect(invoke()).rejects.toThrow(/could not be confirmed/);
    },
  );
  it.each([
    "source_url",
    "description_hash",
    "title",
    "employer",
    "location",
  ] as const)("rejects returned job content mismatch %s", async (key) => {
    electron.confirm.mockResolvedValue({ response: 1 });
    client.importLinkedInJob.mockResolvedValue({
      ...imported,
      job: { ...imported.job!, [key]: "other" },
    });
    await expect(invoke()).rejects.toThrow(/could not be confirmed/);
  });
});
