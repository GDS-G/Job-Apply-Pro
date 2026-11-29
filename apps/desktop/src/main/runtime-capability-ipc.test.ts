import { beforeEach, expect, it, vi } from "vitest";
import {
  RuntimeCapabilityStore,
  disabledCapabilities,
} from "./runtime-capabilities.js";
const electron = vi.hoisted(() => ({
  handlers: new Map<string, (...args: unknown[]) => unknown>(),
  confirm: vi.fn(),
  owner: vi.fn(),
}));
vi.mock("electron", () => ({
  ipcMain: {
    handle: (name: string, fn: (...args: unknown[]) => unknown) =>
      electron.handlers.set(name, fn),
  },
  dialog: { showMessageBox: electron.confirm },
  BrowserWindow: { fromWebContents: electron.owner },
}));
import { registerRuntimeCapabilityIpc } from "./runtime-capability-ipc.js";
const frame = {};
const event = {
  sender: { id: 4, isDestroyed: () => false, mainFrame: frame },
  senderFrame: frame,
};
const command = {
  expected_revision: 0,
  capabilities: {
    browser_enabled: true,
    field_execution_enabled: true,
    submission_review_enabled: false,
    providers: ["LINKEDIN"],
  },
};
const store = { read: vi.fn(), state: vi.fn(), save: vi.fn() };
function invoke(channel: string, ...args: unknown[]) {
  return electron.handlers.get(`runtime-capabilities:${channel}`)!(
    event,
    ...args,
  );
}
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  electron.owner.mockReturnValue({ isDestroyed: () => false });
  electron.confirm.mockResolvedValue({ response: 0 });
  store.read.mockReturnValue({
    schema_version: 1,
    revision: 0,
    capabilities: disabledCapabilities(),
  });
  store.state.mockReturnValue({
    saved: store.read(),
    active: disabledCapabilities(),
    restart_required: false,
  });
  registerRuntimeCapabilityIpc(
    store as unknown as RuntimeCapabilityStore,
    disabledCapabilities(),
  );
});
it("defaults Cancel and does not save, restart or enable a live process", async () => {
  expect(await invoke("save", command)).toBeNull();
  expect(store.save).not.toHaveBeenCalled();
  expect(electron.confirm).toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({
      defaultId: 0,
      cancelId: 0,
      detail: expect.stringContaining("running operations will NOT change"),
    }),
  );
  expect([...electron.handlers.keys()]).toEqual([
    "runtime-capabilities:get",
    "runtime-capabilities:cancel",
    "runtime-capabilities:save",
  ]);
});
it("saves only the exact natively reviewed command", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  await invoke("save", command);
  expect(store.save).toHaveBeenCalledExactlyOnceWith(command);
});
it("rejects a foreign frame before review", async () => {
  await expect(
    electron.handlers.get("runtime-capabilities:save")!(
      { ...event, senderFrame: {} },
      command,
    ),
  ).rejects.toThrow();
  expect(electron.confirm).not.toHaveBeenCalled();
});
it("rejects unknown renderer approval fields before review", async () => {
  await expect(
    invoke("save", { ...command, approved: true }),
  ).rejects.toThrow();
  expect(electron.confirm).not.toHaveBeenCalled();
});
it("rejects stale configuration before review", async () => {
  store.read.mockReturnValue({ revision: 2 });
  await expect(invoke("save", command)).rejects.toThrow(/changed/);
  expect(electron.confirm).not.toHaveBeenCalled();
});
it("rechecks revision inside the store after review", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  store.save.mockImplementation(() => {
    throw new Error("changed");
  });
  await expect(invoke("save", command)).rejects.toThrow(/changed/);
});
it("explicit cancellation while review is open cannot save", async () => {
  electron.confirm.mockImplementation(async () => {
    invoke("cancel");
    return { response: 1 };
  });
  expect(await invoke("save", command)).toBeNull();
  expect(store.save).not.toHaveBeenCalled();
});
it("closed desktop cannot accept the native decision", async () => {
  electron.confirm.mockImplementation(async () => {
    electron.owner.mockReturnValue(null);
    return { response: 1 };
  });
  await expect(invoke("save", command)).rejects.toThrow();
  expect(store.save).not.toHaveBeenCalled();
});
it("holds a shared lock across duplicate review attempts", async () => {
  let finish!: (v: { response: number }) => void;
  electron.confirm.mockReturnValue(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const first = invoke("save", command);
  await expect(invoke("save", command)).rejects.toThrow(
    /open runtime settings/,
  );
  finish({ response: 0 });
  expect(await first).toBeNull();
  expect(electron.confirm).toHaveBeenCalledTimes(1);
});
it("returns the startup snapshot independently of later saves", () => {
  invoke("get");
  expect(store.state).toHaveBeenCalledWith(disabledCapabilities());
});
it("rejects extra arguments for read and cancel", () => {
  expect(() => invoke("get", true)).toThrow();
  expect(() => invoke("cancel", true)).toThrow();
});
