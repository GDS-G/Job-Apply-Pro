import { createHash } from "node:crypto";
import { beforeEach, expect, it, vi } from "vitest";
const electron = vi.hoisted(() => ({
  handlers: new Map<string, (...a: unknown[]) => unknown>(),
  confirm: vi.fn(),
  owner: vi.fn(),
}));
vi.mock("electron", () => ({
  ipcMain: {
    handle: (n: string, h: (...a: unknown[]) => unknown) =>
      electron.handlers.set(n, h),
  },
  dialog: { showMessageBox: electron.confirm },
  BrowserWindow: { fromWebContents: electron.owner },
}));
import {
  registerProviderSetupIpc,
  invalidateProviderSetupReview,
} from "./provider-setup-ipc.js";
const profile = "00000000-0000-4000-8000-000000000001",
  review = "00000000-0000-4000-8000-000000000002",
  session = "00000000-0000-4000-8000-000000000003";
const profileName = `provider-linkedin-${createHash("sha256").update(`provider-setup:${profile}:linkedin`).digest("hex").slice(0, 32)}`;
function view() {
  return {
    id: review,
    scope: {
      profile_id: profile,
      provider: "linkedin",
      browser_session_id: session,
    },
    profile_name: profileName,
    start_url: "https://www.linkedin.com/",
    allowed_origins: ["https://www.linkedin.com", "https://linkedin.com"],
    expires_at: new Date(Date.now() + 300000).toISOString(),
    review_fingerprint: "a".repeat(64),
  };
}
const client = {
  previewProviderSetup: vi.fn(),
  openProviderSetup: vi.fn(),
  listProviderSetupSessions: vi.fn(),
  closeProviderSetup: vi.fn(),
};
const frame = {},
  event = {
    sender: { id: 75, isDestroyed: () => false, mainFrame: frame },
    senderFrame: frame,
  };
const invoke = (...args: unknown[]) =>
  electron.handlers.get("provider-setup:open")!(
    event,
    ...(args.length ? args : [profile, "linkedin"]),
  );
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  electron.owner.mockReturnValue({ isDestroyed: () => false });
  electron.confirm.mockResolvedValue({ response: 0 });
  client.previewProviderSetup.mockResolvedValue(view());
  client.openProviderSetup.mockResolvedValue({
    id: session,
    workflow_id: `provider-setup:${profile}:linkedin`,
    profile_name: profileName,
  });
  registerProviderSetupIpc(client);
});
it("defaults to Cancel and discloses exact profile, origins and persistent cookies", async () => {
  expect(await invoke()).toBeNull();
  expect(client.openProviderSetup).not.toHaveBeenCalled();
  expect(electron.confirm).toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({
      defaultId: 0,
      cancelId: 0,
      detail: expect.stringContaining(profileName),
    }),
  );
  expect(electron.confirm.mock.calls[0]![1].detail).toContain("cookies remain");
});
it("opens only the exact one-use reviewed scope", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  await invoke();
  expect(client.openProviderSetup).toHaveBeenCalledExactlyOnceWith(
    profile,
    review,
    {
      expected_review_fingerprint: "a".repeat(64),
      confirmation_phrase: "OPEN MANUAL PROVIDER SIGN IN",
    },
  );
});
it.each(["candidate", "provider", "origins", "profile", "expiry", "url"])(
  "rejects %s scope confusion",
  async (kind) => {
    const p = view();
    if (kind === "candidate") p.scope.profile_id = review;
    if (kind === "provider") p.scope.provider = "indeed";
    if (kind === "origins") p.allowed_origins.push("https://evil.test");
    if (kind === "profile") p.profile_name = "existing";
    if (kind === "expiry") p.expires_at = "2000-01-01T00:00:00Z";
    if (kind === "url") p.start_url += "login?token=secret";
    client.previewProviderSetup.mockResolvedValue(p);
    await expect(invoke()).rejects.toThrow();
    expect(electron.confirm).not.toHaveBeenCalled();
    expect(client.openProviderSetup).not.toHaveBeenCalled();
  },
);
it("cancels pending review on navigation and rejects repeated clicks", async () => {
  let resolve!: (value: { response: number }) => void;
  electron.confirm.mockImplementation(
    () =>
      new Promise((r) => {
        resolve = r;
      }),
  );
  const first = invoke();
  await vi.waitFor(() => expect(electron.confirm).toHaveBeenCalled());
  await expect(invoke()).rejects.toThrow("already pending");
  invalidateProviderSetupReview(event.sender.id);
  resolve({ response: 1 });
  await expect(first).rejects.toThrow("cancelled");
  expect(client.openProviderSetup).not.toHaveBeenCalled();
});
it("rejects unexpected arguments and non-main-frame requests", async () => {
  await expect(invoke(profile, "linkedin", {})).rejects.toThrow();
  await expect(
    electron.handlers.get("provider-setup:open")!(
      { ...event, senderFrame: {} },
      profile,
      "linkedin",
    ),
  ).rejects.toThrow();
  expect(client.previewProviderSetup).not.toHaveBeenCalled();
});
