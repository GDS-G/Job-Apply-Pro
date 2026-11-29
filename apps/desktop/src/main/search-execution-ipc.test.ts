import { beforeEach, expect, it, vi } from "vitest";
const electron = vi.hoisted(() => ({
  handlers: new Map<string, (...args: unknown[]) => unknown>(),
  confirm: vi.fn(),
  owner: vi.fn(),
}));
vi.mock("electron", () => ({
  ipcMain: {
    handle: (name: string, handler: (...args: unknown[]) => unknown) =>
      electron.handlers.set(name, handler),
  },
  dialog: { showMessageBox: electron.confirm },
  BrowserWindow: { fromWebContents: electron.owner },
}));
import {
  invalidateSearchExecutionReview,
  registerSearchExecutionIpc,
} from "./search-execution-ipc.js";
const profile = "00000000-0000-4000-8000-000000000001",
  execution = "00000000-0000-4000-8000-000000000004";
const reference = {
  policy_id: "00000000-0000-4000-8000-000000000002",
  revision: 3,
};
const account = {
  revision: 2,
  binding: {
    id: "00000000-0000-4000-8000-000000000003",
    profile_id: profile,
    portal: "LINKEDIN",
    browser_engine: "chrome",
    browser_profile_name: "existing",
    allowed_origins: ["https://www.linkedin.com"],
    enabled: true,
  },
};
function preview(capture = false) {
  return {
    id: execution,
    profile_id: profile,
    revision: 1,
    state: capture ? "AWAITING_ACCOUNT" : "PREPARED",
    scope: {
      execution_id: execution,
      profile_id: profile,
      browser_session_id: "00000000-0000-4000-8000-000000000005",
      account,
      policy: {
        revision: 3,
        policy: {
          id: reference.policy_id,
          profile_id: profile,
          account_binding_id: account.binding.id,
          account_binding_revision: 2,
          portal: "LINKEDIN",
          enabled: true,
          saved_search_url:
            "https://www.linkedin.com/jobs/search?keywords=python",
          max_results: 20,
          max_pages: 1,
        },
      },
    },
    open_review_fingerprint: "a".repeat(64),
    expires_at: "2030-01-01T00:00:00Z",
    account_review: capture
      ? {
          source_url: "https://www.linkedin.com/jobs/search?keywords=python",
          page_fingerprint: "page",
          review_fingerprint: "b".repeat(64),
          expires_at: "2030-01-01T00:00:00Z",
        }
      : null,
  };
}
const client = {
  listSearchExecutions: vi.fn(),
  previewSearchOpen: vi.fn(),
  openReviewedSearch: vi.fn(),
  previewSearchAccount: vi.fn(),
  captureReviewedSearch: vi.fn(),
  closeSearchExecution: vi.fn(),
};
const frame = {};
const event = {
  sender: { id: 72, isDestroyed: () => false, mainFrame: frame },
  senderFrame: frame,
};
function invoke(channel = "open", ...args: unknown[]) {
  return electron.handlers.get(`search-execution:${channel}`)!(
    event,
    ...(args.length
      ? args
      : [profile, channel === "open" ? reference : execution]),
  );
}
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  electron.owner.mockReturnValue({ isDestroyed: () => false });
  electron.confirm.mockResolvedValue({ response: 0 });
  client.previewSearchOpen.mockResolvedValue(preview());
  client.previewSearchAccount.mockResolvedValue(preview(true));
  client.listSearchExecutions.mockResolvedValue([]);
  registerSearchExecutionIpc(client);
});
it("defaults to Cancel and never treats opening as account approval", async () => {
  expect(await invoke()).toBeNull();
  expect(client.openReviewedSearch).not.toHaveBeenCalled();
  expect(client.captureReviewedSearch).not.toHaveBeenCalled();
  expect(electron.confirm).toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({
      defaultId: 0,
      cancelId: 0,
      detail: expect.stringContaining("separate account review"),
    }),
  );
});
it("opens only the backend reviewed exact policy snapshot", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  await invoke();
  expect(client.previewSearchOpen).toHaveBeenCalledExactlyOnceWith(
    profile,
    reference,
  );
  expect(client.openReviewedSearch).toHaveBeenCalledExactlyOnceWith(
    profile,
    execution,
    {
      expected_review_fingerprint: "a".repeat(64),
      confirmation_phrase: "OPEN EXACT SAVED SEARCH",
    },
  );
  expect(client.captureReviewedSearch).not.toHaveBeenCalled();
});
it("requires separate account-native review before capture", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  await invoke("capture");
  expect(electron.confirm).toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({
      message: expect.stringContaining("visible browser"),
      detail: expect.stringContaining("No pagination, form filling"),
    }),
  );
  expect(client.captureReviewedSearch).toHaveBeenCalledExactlyOnceWith(
    profile,
    execution,
    {
      expected_review_fingerprint: "b".repeat(64),
      confirmation_phrase: "CAPTURE REVIEWED SEARCH ACCOUNT",
    },
  );
});
it.each(["cancel", "list"])(
  "invalidates native review on %s",
  async (channel) => {
    electron.confirm.mockImplementation(async () => {
      await invoke(channel, profile);
      return { response: 1 };
    });
    await expect(invoke()).rejects.toThrow(/cancelled/);
    expect(client.openReviewedSearch).not.toHaveBeenCalled();
  },
);
it("configuration and candidate navigation invalidate pending review", async () => {
  electron.confirm.mockImplementation(async () => {
    invalidateSearchExecutionReview(event.sender.id);
    return { response: 1 };
  });
  await expect(invoke()).rejects.toThrow(/cancelled/);
  expect(client.openReviewedSearch).not.toHaveBeenCalled();
});
it.each([
  { ...reference, already_approved: true },
  { ...reference, revision: 0 },
  { ...reference, policy_id: "bad" },
])("rejects untrusted approval or malformed reference", async (value) => {
  await expect(invoke("open", profile, value)).rejects.toThrow();
  expect(client.previewSearchOpen).not.toHaveBeenCalled();
});
it("rejects subframes before any preview", async () => {
  await expect(
    electron.handlers.get("search-execution:open")!(
      { ...event, senderFrame: {} },
      profile,
      reference,
    ),
  ).rejects.toThrow();
  expect(client.previewSearchOpen).not.toHaveBeenCalled();
});
it("rejects cross-candidate and stale backend previews", async () => {
  client.previewSearchOpen.mockResolvedValue({
    ...preview(),
    profile_id: execution,
  });
  await expect(invoke()).rejects.toThrow(/scope changed/);
  client.previewSearchOpen.mockResolvedValue({
    ...preview(),
    expires_at: "2020-01-01T00:00:00Z",
  });
  await expect(invoke()).rejects.toThrow(/expired/);
  expect(electron.confirm).not.toHaveBeenCalled();
});
it("blocks duplicate clicks and freezes reference before native review", async () => {
  let finish!: (value: { response: number }) => void;
  electron.confirm.mockImplementation(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  const input = { ...reference },
    first = invoke("open", profile, input);
  await vi.waitFor(() => expect(electron.confirm).toHaveBeenCalledOnce());
  input.revision = 99;
  await expect(invoke()).rejects.toThrow(/already pending/);
  finish({ response: 1 });
  await first;
  expect(client.previewSearchOpen).toHaveBeenCalledExactlyOnceWith(
    profile,
    reference,
  );
  expect(client.openReviewedSearch).toHaveBeenCalledOnce();
});
it("returns backend intervention holds without claiming capture success", async () => {
  const held = {
    ...preview(true),
    state: "HELD",
    hold_reason: "SEARCH_PAGE_REQUIRES_INTERVENTION",
  };
  client.previewSearchAccount.mockResolvedValue(held);
  expect(await invoke("capture")).toEqual(held);
  expect(electron.confirm).not.toHaveBeenCalled();
  expect(client.captureReviewedSearch).not.toHaveBeenCalled();
});
