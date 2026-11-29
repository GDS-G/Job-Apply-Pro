import type { IpcMainInvokeEvent } from "electron";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BackendClient } from "./backend-client.js";
import { registerCandidateProfilesIpc } from "./candidate-profiles-ipc.js";

type Handler = (event: IpcMainInvokeEvent, ...args: unknown[]) => unknown;
const { handlers, exposeInMainWorld, rendererInvoke } = vi.hoisted(() => ({
  handlers: new Map<string, Handler>(),
  exposeInMainWorld: vi.fn(),
  rendererInvoke: vi.fn(),
}));
vi.mock("electron", () => ({
  ipcMain: {
    handle: (name: string, listener: Handler) => handlers.set(name, listener),
  },
  contextBridge: { exposeInMainWorld },
  ipcRenderer: { invoke: rendererInvoke },
}));

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("candidate profile catalog boundary", () => {
  it("uses authenticated GET and sends only summaries to the renderer", async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      json: async () => [
        {
          id: "profile-2",
          display_name: "Second profile",
          contact: { email: "not-for-the-renderer@example.invalid" },
        },
      ],
    }));
    vi.stubGlobal("fetch", fetchMock);
    const client = new BackendClient(
      "http://127.0.0.1:8765/api/v1",
      "synthetic-token",
    );
    expect(await client.listCandidates()).toEqual([
      { id: "profile-2", display_name: "Second profile" },
    ]);
    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, options] = fetchMock.mock.calls[0] as unknown as [
      string,
      RequestInit,
    ];
    expect(url).toBe("http://127.0.0.1:8765/api/v1/candidates");
    expect(options.method).toBeUndefined();
    expect(options.body).toBeUndefined();
    expect(options.headers).toEqual({
      "Content-Type": "application/json",
      "X-Job-Apply-Pro-Token": "synthetic-token",
    });
  });

  it("rejects malformed summaries without exposing returned values", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        json: async () => [
          { id: "profile-2", display_name: { private_value: "private" } },
        ],
      })),
    );
    const client = new BackendClient("http://127.0.0.1/api/v1", "synthetic");
    await expect(client.listCandidates()).rejects.toThrow(
      "Candidate profile summary is invalid.",
    );
  });

  it("forwards only the read-only catalog operation through IPC", async () => {
    handlers.clear();
    const result = [{ id: "profile-2", display_name: "Second profile" }];
    const listCandidates = vi.fn(async () => result);
    registerCandidateProfilesIpc({ listCandidates });
    const handler = handlers.get("workbench:list-candidates");
    expect(handler).toBeDefined();
    expect(await handler!({} as IpcMainInvokeEvent)).toBe(result);
    expect(listCandidates).toHaveBeenCalledExactlyOnceWith();
  });

  it("exposes a fixed preload channel without accepting request details", async () => {
    exposeInMainWorld.mockClear();
    rendererInvoke.mockReset();
    await import("../preload/index.js");
    const [name, bridge] = exposeInMainWorld.mock.calls[0] as [
      string,
      { workbench: { listCandidates: () => Promise<unknown> } },
    ];
    expect(name).toBe("jobApplyPro");
    await bridge.workbench.listCandidates();
    expect(rendererInvoke).toHaveBeenCalledExactlyOnceWith(
      "workbench:list-candidates",
    );
  });
});
