import { afterEach, expect, it, vi } from "vitest";
import type { IpcMainInvokeEvent } from "electron";
import type { RecurringPreparationView } from "@job-apply-pro/contracts";
import { registerRecurringPreparationIpc } from "./recurring-preparation-ipc.js";
import { BackendClient } from "./backend-client.js";
type Handler = (e: IpcMainInvokeEvent, ...args: unknown[]) => Promise<unknown>;
const { handlers, assertSender } = vi.hoisted(() => ({
  handlers: new Map<string, Handler>(),
  assertSender: vi.fn(),
}));
vi.mock("electron", () => ({
  ipcMain: { handle: (name: string, fn: Handler) => handlers.set(name, fn) },
}));
vi.mock("./application-planning-ipc.js", () => ({
  assertPlanningSender: assertSender,
}));
const profile = "00000000-0000-4000-8000-000000000001";
const command = {
  occurrence_id: "a".repeat(64),
  canonical_identity: "b".repeat(64),
  expected_page_fingerprint: "page",
};
const row = {
  preparation: {
    id: profile,
    profile_id: profile,
    grant_id: profile,
    occurrence_id: command.occurrence_id,
    source_fingerprint: "c".repeat(64),
    state: "NEEDS_FULL_POSTING",
    applications_created: 0,
    listing: {
      canonical_identity: command.canonical_identity,
      disposition: "NEW_ELIGIBLE",
      assessment: { eligible: true, outcome: "MATCH" },
    },
  },
  reviewed_workflow_id: null,
} as RecurringPreparationView;
const event = { sender: { id: 12 } } as IpcMainInvokeEvent;
function setup() {
  const client = {
    listRecurringPreparations: vi.fn(async () => [row]),
    prepareRecurringListing: vi.fn(async () => row),
  };
  registerRecurringPreparationIpc(client);
  return client;
}
afterEach(() => {
  handlers.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  assertSender.mockReset();
});
it("keeps local preparation explicit and forwards exact candidate/source", async () => {
  const client = setup();
  expect(client.prepareRecurringListing).not.toHaveBeenCalled();
  await handlers.get("recurring-preparation:prepare")!(event, profile, command);
  expect(client.prepareRecurringListing).toHaveBeenCalledExactlyOnceWith(
    profile,
    command,
  );
  expect(assertSender).toHaveBeenCalledWith(event);
});
it("rejects forged sender before reaching backend", async () => {
  const client = setup();
  assertSender.mockImplementation(() => {
    throw Error("wrong sender");
  });
  await expect(
    handlers.get("recurring-preparation:list")!(event, profile),
  ).rejects.toThrow();
  expect(client.listRecurringPreparations).not.toHaveBeenCalled();
});
it("rejects extra authorization fields and malformed identities", async () => {
  const client = setup();
  for (const input of [
    { ...command, grant: "forge" },
    { ...command, canonical_identity: "bad" },
    { ...command, expected_page_fingerprint: "\n" },
  ])
    await expect(
      handlers.get("recurring-preparation:prepare")!(event, profile, input),
    ).rejects.toThrow();
  expect(client.prepareRecurringListing).not.toHaveBeenCalled();
});
it("rejects cross-candidate and application-creating responses", async () => {
  const client = setup();
  for (const p of [
    { ...row.preparation, profile_id: "other" },
    { ...row.preparation, applications_created: 1 },
  ]) {
    client.prepareRecurringListing.mockResolvedValueOnce({
      ...row,
      preparation: p,
    } as RecurringPreparationView);
    await expect(
      handlers.get("recurring-preparation:prepare")!(event, profile, command),
    ).rejects.toThrow();
  }
});
it("blocks repeat clicks and releases lock after uncertain result", async () => {
  const client = setup();
  let reject!: (reason: Error) => void;
  client.prepareRecurringListing.mockReturnValueOnce(
    new Promise((_, r) => {
      reject = r;
    }),
  );
  const first = handlers.get("recurring-preparation:prepare")!(
    event,
    profile,
    command,
  );
  await expect(
    handlers.get("recurring-preparation:prepare")!(event, profile, command),
  ).rejects.toThrow("pending");
  reject(Error("lost response"));
  await expect(first).rejects.toThrow();
  await handlers.get("recurring-preparation:list")!(event, profile);
  expect(client.prepareRecurringListing).toHaveBeenCalledTimes(1);
});
it("uses authenticated direct-body backend route", async () => {
  const fetchMock = vi.fn(async () => ({ ok: true, json: async () => row }));
  vi.stubGlobal("fetch", fetchMock);
  const client = new BackendClient("http://127.0.0.1/api/v1", "synthetic");
  await client.prepareRecurringListing(profile, command);
  const [url, options] = fetchMock.mock.calls[0] as unknown as [
    string,
    RequestInit,
  ];
  expect(url).toBe(
    `http://127.0.0.1/api/v1/search/profiles/${profile}/recurring-preparations`,
  );
  expect(options.body).toBe(JSON.stringify(command));
  expect(options.headers).toMatchObject({
    "X-Job-Apply-Pro-Token": "synthetic",
  });
});
