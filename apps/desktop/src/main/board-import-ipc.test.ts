import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  boardFixture,
  boards,
  input,
  workflow,
} from "../test-fixtures/board-import.js";

const { source: savedSource, imported, run } = boardFixture();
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
import { registerBoardImportIpc } from "./board-import-ipc.js";

const client = {
  listWorkflows: vi.fn(),
  listSupervisedPortalRuns: vi.fn(),
  reviewBoardSavedSource: vi.fn(),
  importBoardJob: vi.fn(),
};
const frame = {};
const event = {
  sender: { isDestroyed: () => false, mainFrame: frame },
  senderFrame: frame,
};
function invoke(value: unknown = input, sender: unknown = event) {
  return electron.handlers.get("discovery:board-save-reviewed")!(sender, value);
}
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  electron.owner.mockReturnValue({ isDestroyed: () => false });
  client.listWorkflows.mockResolvedValue([workflow]);
  client.listSupervisedPortalRuns.mockResolvedValue([run]);
  client.reviewBoardSavedSource.mockResolvedValue(structuredClone(savedSource));
  client.importBoardJob.mockResolvedValue(structuredClone(imported));
  electron.confirm.mockResolvedValue({ response: 0 });
  registerBoardImportIpc(client);
});
describe("reviewed board local save", () => {
  it("defaults native confirmation to Cancel and makes no import on cancellation", async () => {
    expect(await invoke()).toBeNull();
    expect(electron.confirm).toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({
        defaultId: 0,
        cancelId: 0,
        buttons: ["Cancel", "Save board job locally"],
        detail: expect.stringContaining("Fixture Candidate"),
      }),
    );
    expect(client.importBoardJob).not.toHaveBeenCalled();
  });
  it("imports only backend-derived content after exact capture confirmation", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    expect(await invoke()).toEqual(imported);
    const { run_id, ...capture } = input;
    expect(client.importBoardJob).toHaveBeenCalledExactlyOnceWith(run_id, {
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
  ])(
    "rejects malformed/extra input before reads or mutation: %j",
    async (value) => {
      await expect(invoke(value)).rejects.toThrow();
      expect(client.listWorkflows).not.toHaveBeenCalled();
      expect(client.reviewBoardSavedSource).not.toHaveBeenCalled();
      expect(client.importBoardJob).not.toHaveBeenCalled();
    },
  );
  it("refuses a different profile before browser preview", async () => {
    client.listWorkflows.mockResolvedValue([
      { ...workflow, profile_id: "other" },
    ]);
    await expect(invoke()).rejects.toThrow(/could not be confirmed/);
    expect(client.reviewBoardSavedSource).not.toHaveBeenCalled();
    expect(electron.confirm).not.toHaveBeenCalled();
  });
  it.each([
    "run_id",
    "workflow_id",
    "browser_session_id",
    "page_fingerprint",
  ] as const)("refuses stale capture %s before dialog/import", async (key) => {
    client.reviewBoardSavedSource.mockResolvedValue({
      ...savedSource,
      capture: { ...savedSource.capture, [key]: "other" },
    });
    await expect(invoke()).rejects.toThrow(/could not be confirmed/);
    expect(electron.confirm).not.toHaveBeenCalled();
    expect(client.importBoardJob).not.toHaveBeenCalled();
  });
  it.each(["job_id", "id", "workflow_id", "profile_id"] as const)(
    "rejects result application mismatch %s",
    async (key) => {
      electron.confirm.mockResolvedValue({ response: 1 });
      client.importBoardJob.mockResolvedValue({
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
    client.importBoardJob.mockResolvedValue({
      ...imported,
      job: { ...imported.job!, [key]: "other" },
    });
    await expect(invoke()).rejects.toThrow(/could not be confirmed/);
  });
});

describe("board save current-window and single-dialog admission", () => {
  it.each(boards)("saves %s with exact backend source", async (portal) => {
    const fixture = boardFixture(portal);
    client.listSupervisedPortalRuns.mockResolvedValue([fixture.run]);
    client.reviewBoardSavedSource.mockResolvedValue(fixture.source);
    client.importBoardJob.mockResolvedValue(fixture.imported);
    electron.confirm.mockResolvedValue({ response: 1 });
    expect(await invoke()).toEqual(fixture.imported);
  });
  it("refuses foreign frames and destroyed windows before reads", async () => {
    await expect(
      invoke(input, { ...event, senderFrame: {} }),
    ).rejects.toThrow();
    electron.owner.mockReturnValue(null);
    await expect(invoke()).rejects.toThrow();
    expect(client.listWorkflows).not.toHaveBeenCalled();
  });
  it("prevents overlapping dialogs and imports for the same run", async () => {
    let finish!: (value: { response: number }) => void;
    electron.confirm.mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    const first = invoke();
    await vi.waitFor(() => expect(electron.confirm).toHaveBeenCalledTimes(1));
    await expect(invoke()).rejects.toThrow(/already being reviewed/);
    finish({ response: 0 });
    expect(await first).toBeNull();
    expect(client.importBoardJob).not.toHaveBeenCalled();
  });
  it("does not retry or disclose a failed import", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    client.importBoardJob.mockRejectedValue(
      new Error("secret provider payload"),
    );
    await expect(invoke()).rejects.toThrow(/could not be confirmed/);
    expect(client.importBoardJob).toHaveBeenCalledTimes(1);
  });
});

it("refuses a window closed while native review was pending", async () => {
  electron.confirm.mockImplementation(async () => {
    electron.owner.mockReturnValue(null);
    return { response: 1 };
  });
  await expect(invoke()).rejects.toThrow(/could not be confirmed/);
  expect(client.importBoardJob).not.toHaveBeenCalled();
});
it("refuses a challenged run before reviewing source", async () => {
  client.listSupervisedPortalRuns.mockResolvedValue([
    { ...run, intervention_reasons: ["CAPTCHA"] },
  ]);
  await expect(invoke()).rejects.toThrow(/could not be confirmed/);
  expect(client.reviewBoardSavedSource).not.toHaveBeenCalled();
});
