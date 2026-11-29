import { beforeEach, expect, it, vi } from "vitest";
const electron = vi.hoisted(() => ({
  handlers: new Map<string, (...args: unknown[]) => unknown>(),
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
  registerRecurringSearchIpc,
  invalidateRecurringSearchReview,
} from "./recurring-search-ipc.js";
const profile = "00000000-0000-4000-8000-000000000001",
  source = "00000000-0000-4000-8000-000000000002",
  grant = "00000000-0000-4000-8000-000000000003";
const command = {
  source_execution_id: source,
  time_zone: "UTC",
  hour: 9,
  minute: 0,
  weekdays: [0, 1, 2, 3, 4],
  expires_at: new Date(Date.now() + 7 * 86400000).toISOString(),
  max_runs: 7,
  max_results_per_run: 20,
};
function view() {
  return {
    id: grant,
    profile_id: profile,
    revision: 1,
    state: "PREVIEW",
    source_execution_id: source,
    scope: {
      execution_id: source,
      profile_id: profile,
      browser_session_id: "session",
      policy: {
        revision: 1,
        policy: {
          id: source,
          profile_id: profile,
          account_binding_id: grant,
          account_binding_revision: 1,
          portal: "LINKEDIN",
          enabled: true,
          max_pages: 1,
          max_results: 20,
          saved_search_url: "https://www.linkedin.com/jobs/search?q=python",
          filters: { remote: true },
        },
      },
      account: {
        revision: 1,
        binding: {
          id: grant,
          profile_id: profile,
          portal: "LINKEDIN",
          enabled: true,
          browser_profile_name: "existing",
          browser_engine: "chrome",
          allowed_origins: ["https://www.linkedin.com"],
        },
      },
    },
    schedule: {
      id: source,
      profile_id: profile,
      enabled: true,
      time_zone: "UTC",
      hour: 9,
      minute: 0,
      weekdays: [0, 1, 2, 3, 4],
      max_catch_up_days: 0,
      max_jobs_per_run: 20,
      search_policies: [{ policy_id: source, revision: 1 }],
    },
    account_context_fingerprint: "a".repeat(64),
    candidate_fingerprint: "b".repeat(64),
    review_fingerprint: "c".repeat(64),
    review_expires_at: new Date(Date.now() + 60000).toISOString(),
    expires_at: command.expires_at,
    max_runs: 7,
    max_results_per_run: 20,
  };
}
const client = {
  listRecurringSearches: vi.fn(),
  previewRecurringSearch: vi.fn(),
  approveRecurringSearch: vi.fn(),
  controlRecurringSearch: vi.fn(),
  listRecurringSearchOccurrences: vi.fn(),
};
const frame = {},
  event = {
    sender: { id: 83, isDestroyed: () => false, mainFrame: frame },
    senderFrame: frame,
  };
function invoke(op = "review", ...args: unknown[]) {
  return electron.handlers.get(`recurring-search:${op}`)!(
    event,
    ...(args.length ? args : [profile, command]),
  );
}
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  electron.owner.mockReturnValue({ isDestroyed: () => false });
  electron.confirm.mockResolvedValue({ response: 0 });
  client.previewRecurringSearch.mockResolvedValue(view());
  client.listRecurringSearches.mockResolvedValue([view()]);
  client.approveRecurringSearch.mockImplementation(async () => ({
    ...view(),
    state: "ACTIVE",
    revision: 2,
  }));
  registerRecurringSearchIpc(client);
});
it("defaults to Cancel with exact scope and no application authority", async () => {
  expect(await invoke()).toBeNull();
  expect(client.approveRecurringSearch).not.toHaveBeenCalled();
  expect(electron.confirm).toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({
      defaultId: 0,
      cancelId: 0,
      detail: expect.stringContaining("no missed catch-up"),
    }),
  );
  const detail = electron.confirm.mock.calls[0]![1].detail;
  for (const text of [
    "existing",
    "remote",
    "UTC",
    "Restart holds",
    "application transmission",
    "20 searches",
  ])
    expect(detail).toContain(text);
});
it("approves the exact backend revision and review fingerprint", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  await invoke();
  expect(client.approveRecurringSearch).toHaveBeenCalledExactlyOnceWith(
    profile,
    grant,
    {
      expected_revision: 1,
      expected_review_fingerprint: "c".repeat(64),
      confirmation_phrase: "ALLOW RECURRING READ ONLY SEARCH",
    },
  );
});
it.each([
  "profile",
  "time",
  "expiry",
  "account",
  "source",
  "catch-up",
  "budget",
  "fingerprint",
])("rejects changed %s before confirmation", async (kind) => {
  const g = view();
  if (kind === "profile") g.profile_id = source;
  if (kind === "time") g.schedule.hour = 10;
  if (kind === "expiry") g.review_expires_at = "2020-01-01T00:00:00Z";
  if (kind === "account") g.scope.account.binding.profile_id = source;
  if (kind === "source") g.source_execution_id = grant;
  if (kind === "catch-up") g.schedule.max_catch_up_days = 1;
  if (kind === "budget") g.max_runs = 30;
  if (kind === "fingerprint") g.review_fingerprint = "bad";
  client.previewRecurringSearch.mockResolvedValue(g);
  await expect(invoke()).rejects.toThrow();
  expect(electron.confirm).not.toHaveBeenCalled();
  expect(client.approveRecurringSearch).not.toHaveBeenCalled();
});
it.each([
  { ...command, max_runs: 32 },
  { ...command, extra: true },
  { ...command, weekdays: [0, 0] },
  { ...command, time_zone: "not-a-zone" },
  { ...command, expires_at: "2020-01-01T00:00:00Z" },
])("rejects malformed commands", async (c) => {
  await expect(invoke("review", profile, c)).rejects.toThrow();
  expect(client.previewRecurringSearch).not.toHaveBeenCalled();
});
it("invalidates review across cancellation or navigation", async () => {
  electron.confirm.mockImplementation(async () => {
    invalidateRecurringSearchReview(event.sender.id);
    return { response: 1 };
  });
  await expect(invoke()).rejects.toThrow(/cancelled/);
  expect(client.approveRecurringSearch).not.toHaveBeenCalled();
});
it("blocks repeated clicks and freezes command inputs", async () => {
  let finish!: (v: { response: number }) => void;
  electron.confirm.mockImplementation(() => new Promise((r) => (finish = r)));
  const c = { ...command, weekdays: [...command.weekdays] },
    first = invoke("review", profile, c);
  await vi.waitFor(() => expect(electron.confirm).toHaveBeenCalledOnce());
  c.max_runs = 31;
  c.weekdays.push(6);
  await expect(invoke()).rejects.toThrow(/already pending/);
  finish({ response: 1 });
  await first;
  expect(client.previewRecurringSearch.mock.calls[0]![1]).toEqual(command);
});
it("rejects subframes and expired confirmation", async () => {
  await expect(
    electron.handlers.get("recurring-search:review")!(
      { ...event, senderFrame: {} },
      profile,
      command,
    ),
  ).rejects.toThrow();
  electron.confirm.mockImplementation(async () => {
    vi.spyOn(Date, "now").mockReturnValue(Date.now() + 120000);
    return { response: 1 };
  });
  try {
    await expect(invoke()).rejects.toThrow(/expired/);
    expect(client.approveRecurringSearch).not.toHaveBeenCalled();
  } finally {
    vi.restoreAllMocks();
  }
});
it("does not retry an uncertain approval response", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  client.approveRecurringSearch.mockRejectedValue(new Error("lost response"));
  await expect(invoke()).rejects.toThrow("lost response");
  expect(client.approveRecurringSearch).toHaveBeenCalledOnce();
});
it("pause/revoke use native Cancel-default controls and exact revision", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  client.controlRecurringSearch.mockResolvedValue({
    ...view(),
    revision: 2,
    state: "PAUSED",
  });
  await invoke("control", profile, grant, {
    expected_revision: 1,
    action: "PAUSE",
  });
  expect(client.controlRecurringSearch).toHaveBeenCalledExactlyOnceWith(
    profile,
    grant,
    { expected_revision: 1, action: "PAUSE" },
  );
});
it("history rejects cross-candidate and application-producing rows", async () => {
  client.listRecurringSearchOccurrences.mockResolvedValue([
    {
      profile_id: source,
      scope: { profile_id: profile },
      grant_id: grant,
      applications_created: 0,
    },
  ]);
  await expect(invoke("occurrences", profile, grant)).rejects.toThrow(/scope/);
});
