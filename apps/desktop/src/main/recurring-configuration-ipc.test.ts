import type { IpcMainInvokeEvent } from "electron";
import { afterEach, expect, it, vi } from "vitest";
import { BackendClient } from "./backend-client.js";
import { registerRecurringConfigurationIpc } from "./recurring-configuration-ipc.js";
type Handler = (event: IpcMainInvokeEvent, ...args: unknown[]) => unknown;
const { handlers } = vi.hoisted(() => ({
  handlers: new Map<string, Handler>(),
}));
vi.mock("electron", () => ({
  ipcMain: {
    handle: (name: string, handler: Handler) => handlers.set(name, handler),
  },
}));
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
it("offers only configuration channels and forwards revision unchanged", async () => {
  const client = {
    getRecurringConfiguration: vi.fn(),
    saveRecurringSchedule: vi.fn(),
    saveRecurringBudget: vi.fn(),
  };
  registerRecurringConfigurationIpc(client);
  expect([...handlers.keys()]).toEqual([
    "recurring:get",
    "recurring:schedule",
    "recurring:budget",
  ]);
  const command = { expected_revision: 7, max_dispatches_per_utc_day: 4 };
  await handlers.get("recurring:budget")!(
    {} as IpcMainInvokeEvent,
    "profile-a",
    command,
  );
  expect(client.saveRecurringBudget).toHaveBeenCalledExactlyOnceWith(
    "profile-a",
    command,
  );
});
it("uses authenticated configuration POST and scopes the encoded profile path", async () => {
  const fetchMock = vi.fn(async () => ({ ok: true, json: async () => ({}) }));
  vi.stubGlobal("fetch", fetchMock);
  const client = new BackendClient(
    "http://127.0.0.1/api/v1",
    "synthetic-token",
  );
  const command = { expected_revision: 2, max_dispatches_per_utc_day: 3 };
  await client.saveRecurringBudget("profile/a", command);
  const [url, options] = fetchMock.mock.calls[0] as unknown as [
    string,
    RequestInit,
  ];
  expect(url).toBe(
    "http://127.0.0.1/api/v1/recurring/profiles/profile%2Fa/budget",
  );
  expect(options.method).toBe("POST");
  expect(options.body).toBe(JSON.stringify(command));
  expect(options.headers).toMatchObject({
    "X-Job-Apply-Pro-Token": "synthetic-token",
  });
});
