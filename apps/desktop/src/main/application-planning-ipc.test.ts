import type { IpcMainInvokeEvent } from "electron";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BackendClient } from "./backend-client.js";
import { registerApplicationPlanningIpc } from "./application-planning-ipc.js";
type Handler = (event: IpcMainInvokeEvent, ...args: unknown[]) => unknown;
const { handlers, owner } = vi.hoisted(() => ({
  handlers: new Map<string, Handler>(),
  owner: vi.fn(),
}));
vi.mock("electron", () => ({
  ipcMain: {
    handle: (name: string, handler: Handler) => handlers.set(name, handler),
  },
  BrowserWindow: { fromWebContents: owner },
}));
const id = "6f3cf568-ec3b-4d8c-bccb-49ca1db4bb35";
const fingerprint = "a".repeat(32);
function setup() {
  const frame = {};
  const event = {
    sender: { isDestroyed: () => false, mainFrame: frame },
    senderFrame: frame,
  } as unknown as IpcMainInvokeEvent;
  owner.mockReturnValue({ isDestroyed: () => false });
  const client = {
    previewApplicationRoute: vi.fn(),
    previewFullApplication: vi.fn(),
    reviewBoardAssessment: vi.fn(),
  };
  registerApplicationPlanningIpc(client);
  return { event, client };
}
afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});
describe("application planning boundary", () => {
  it("uses authenticated preview-only endpoints and exact payloads", async () => {
    const fetcher = vi.fn(async () => ({ ok: true, json: async () => ({}) }));
    vi.stubGlobal("fetch", fetcher);
    const client = new BackendClient(
      "http://127.0.0.1:8765/api/v1",
      "fixture-token",
    );
    await client.previewApplicationRoute(id, "control:1", fingerprint);
    await client.previewFullApplication(id, fingerprint);
    expect(
      fetcher.mock.calls.map((call) => (call as unknown as [string])[0]),
    ).toEqual([
      `http://127.0.0.1:8765/api/v1/portals/supervised/runs/${id}/links/control%3A1/application-route`,
      `http://127.0.0.1:8765/api/v1/portals/supervised/runs/${id}/full-application/preview`,
    ]);
    for (const call of fetcher.mock.calls) {
      const options = (call as unknown as [string, RequestInit])[1];
      expect(options.method).toBe("POST");
      expect(options.body).toBe(
        JSON.stringify({ expected_page_fingerprint: fingerprint }),
      );
      expect(options.headers).toHaveProperty(
        "X-Job-Apply-Pro-Token",
        "fixture-token",
      );
    }
  });
  it("fetches a board assessment with authenticated GET", async () => {
    const fetcher = vi.fn(async () => ({ ok: true, json: async () => ({}) }));
    vi.stubGlobal("fetch", fetcher);
    await new BackendClient(
      "http://127.0.0.1:8765/api/v1",
      "fixture-token",
    ).reviewBoardAssessment(id);
    const [url, options] = fetcher.mock.calls[0] as unknown as [
      string,
      RequestInit,
    ];
    expect(url).toBe(
      `http://127.0.0.1:8765/api/v1/portals/supervised/runs/${id}/board-assessment`,
    );
    expect(options.method).toBe("GET");
    expect(options.body).toBeUndefined();
    expect(options.headers).toHaveProperty(
      "X-Job-Apply-Pro-Token",
      "fixture-token",
    );
    const { event, client } = setup();
    handlers.get("portals:review-board-assessment")!(event, id);
    expect(client.reviewBoardAssessment).toHaveBeenCalledExactlyOnceWith(id);
    for (const args of [[id, "extra"], ["../run"], [id + "\n"]])
      expect(() =>
        handlers.get("portals:review-board-assessment")!(event, ...args),
      ).toThrow();
  });
  it("forwards valid typed requests", () => {
    const { event, client } = setup();
    handlers.get("portals:preview-application-route")!(
      event,
      id,
      "control:1",
      fingerprint,
    );
    handlers.get("portals:preview-full-application")!(event, id, fingerprint);
    expect(client.previewApplicationRoute).toHaveBeenCalledExactlyOnceWith(
      id,
      "control:1",
      fingerprint,
    );
    expect(client.previewFullApplication).toHaveBeenCalledExactlyOnceWith(
      id,
      fingerprint,
    );
  });
  it.each([
    ["../run", "control", fingerprint],
    [id, " bad", fingerprint],
    [id, "x\n", fingerprint],
    [id, "a".repeat(201), fingerprint],
    [id, "control", "bad"],
    [id, "control", fingerprint, "extra"],
  ])("rejects malformed route arguments %j", (...args) => {
    const { event, client } = setup();
    expect(() =>
      handlers.get("portals:preview-application-route")!(event, ...args),
    ).toThrow();
    expect(client.previewApplicationRoute).not.toHaveBeenCalled();
  });
  it("rejects child frames and unknown windows before backend access", () => {
    const { event, client } = setup();
    expect(() =>
      handlers.get("portals:preview-full-application")!(
        { ...event, senderFrame: {} } as IpcMainInvokeEvent,
        id,
        fingerprint,
      ),
    ).toThrow();
    owner.mockReturnValue(null);
    expect(() =>
      handlers.get("portals:preview-full-application")!(event, id, fingerprint),
    ).toThrow();
    expect(client.previewFullApplication).not.toHaveBeenCalled();
  });
});
