import { beforeEach, expect, it, vi } from "vitest";
import { BackendClient } from "./backend-client.js";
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
import { registerSearchConfigurationIpc } from "./search-configuration-ipc.js";
const profile = "00000000-0000-4000-8000-000000000001",
  bid = "00000000-0000-4000-8000-000000000002";
const binding = {
  id: bid,
  profile_id: profile,
  portal: "LINKEDIN",
  browser_engine: "chrome",
  browser_profile_name: "saved",
  allowed_origins: ["https://www.linkedin.com"],
  enabled: false,
};
const command = { binding, expected_revision: 0 };
const browser = {
  engine: "chrome",
  profile_name: "saved",
  state: "AVAILABLE",
  allowed_origins: binding.allowed_origins,
};
const client = {
  reviewCapturedSearch: vi.fn(),
  getSearchConfiguration: vi.fn(),
  listBrowserProfiles: vi.fn(),
  saveAccountBinding: vi.fn(),
  saveSearchPolicy: vi.fn(),
};
const frame = {};
const event = {
  sender: { id: 7, isDestroyed: () => false, mainFrame: frame },
  senderFrame: frame,
};
function invoke(channel = "search:binding", ...args: unknown[]) {
  return electron.handlers.get(channel)!(
    event,
    ...(args.length ? args : [profile, command]),
  );
}
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  electron.owner.mockReturnValue({ isDestroyed: () => false });
  client.getSearchConfiguration.mockResolvedValue({
    bindings: [],
    policies: [],
    execution_available: false,
  });
  client.listBrowserProfiles.mockResolvedValue([browser]);
  client.saveAccountBinding.mockResolvedValue({ binding, revision: 1 });
  electron.confirm.mockResolvedValue({ response: 0 });
  registerSearchConfigurationIpc(client);
});
it("cancels by default without persisting or exposing an execution channel", async () => {
  expect(await invoke()).toBeNull();
  expect(client.saveAccountBinding).not.toHaveBeenCalled();
  expect(electron.confirm).toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({
      defaultId: 0,
      cancelId: 0,
      detail: expect.stringContaining("does not sign in"),
    }),
  );
  expect([...electron.handlers.keys()]).toEqual([
    "search:get",
    "search:cancel-review",
    "search:captured-results",
    "search:binding",
    "search:policy",
  ]);
});
it("saves exactly the approved candidate configuration after revalidation", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  await invoke();
  expect(client.getSearchConfiguration).toHaveBeenCalledTimes(2);
  expect(client.listBrowserProfiles).toHaveBeenCalledTimes(2);
  expect(client.saveAccountBinding).toHaveBeenCalledExactlyOnceWith(
    profile,
    command,
  );
});
it.each([
  { ...command, expected_revision: -1 },
  { ...command, surprise: true },
  { ...command, binding: { ...binding, profile_id: bid } },
  {
    ...command,
    binding: { ...binding, allowed_origins: ["https://www.linkedin.com/jobs"] },
  },
  { ...command, binding: { ...binding, browser_profile_name: "../secret" } },
])("rejects invalid payload before review", async (bad) => {
  await expect(invoke("search:binding", profile, bad)).rejects.toThrow();
  expect(electron.confirm).not.toHaveBeenCalled();
  expect(client.saveAccountBinding).not.toHaveBeenCalled();
});
it("rejects subframes", async () => {
  await expect(
    electron.handlers.get("search:binding")!(
      { ...event, senderFrame: {} },
      profile,
      command,
    ),
  ).rejects.toThrow();
  expect(electron.confirm).not.toHaveBeenCalled();
});
it.each(["ACTIVE", "RETIRED", "CLEANUP_PENDING"])(
  "rejects unavailable browser %s",
  async (state) => {
    client.listBrowserProfiles.mockResolvedValue([{ ...browser, state }]);
    await expect(invoke()).rejects.toThrow();
    expect(electron.confirm).not.toHaveBeenCalled();
  },
);
it("blocks revision changes while native review is open", async () => {
  electron.confirm.mockImplementation(async () => {
    client.getSearchConfiguration.mockResolvedValue({
      bindings: [{ binding, revision: 1 }],
      policies: [],
    });
    return { response: 1 };
  });
  await expect(invoke()).rejects.toThrow(/revision changed/);
  expect(client.saveAccountBinding).not.toHaveBeenCalled();
});
it.each(["search:get", "search:cancel-review"])(
  "blocks stale approval after %s",
  async (channel) => {
    electron.confirm.mockImplementation(async () => {
      await invoke(channel, bid);
      return { response: 1 };
    });
    await expect(invoke()).rejects.toThrow(/cancelled or candidate changed/);
    expect(client.saveAccountBinding).not.toHaveBeenCalled();
  },
);
it("rejects repeated saves while a review is pending and snapshots input", async () => {
  let finish!: (v: { response: number }) => void;
  electron.confirm.mockImplementation(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  const input = structuredClone(command),
    first = invoke("search:binding", profile, input);
  await vi.waitFor(() => expect(electron.confirm).toHaveBeenCalledOnce());
  input.binding.portal = "INDEED";
  await expect(invoke()).rejects.toThrow(/already pending/);
  finish({ response: 1 });
  await first;
  expect(client.saveAccountBinding).toHaveBeenCalledExactlyOnceWith(
    profile,
    command,
  );
});
it("uses the authenticated encoded local API path", async () => {
  const fetch = vi
    .spyOn(globalThis, "fetch")
    .mockResolvedValue({ ok: true, json: async () => ({}) } as Response);
  try {
    await new BackendClient(
      "http://127.0.0.1/api/v1",
      "synthetic-token",
    ).getSearchConfiguration("profile/a");
    expect(fetch).toHaveBeenCalledWith(
      "http://127.0.0.1/api/v1/search/profiles/profile%2Fa",
      expect.objectContaining({
        headers: expect.objectContaining({
          "X-Job-Apply-Pro-Token": "synthetic-token",
        }),
      }),
    );
  } finally {
    fetch.mockRestore();
  }
});

it("forwards only exact cached-review pins without approval or saving", async () => {
  const input = {
    reference: { policy_id: bid, revision: 2 },
    run_id: bid,
    browser_session_id: bid,
    page_fingerprint: "observed",
  };
  await invoke("search:captured-results", profile, input);
  expect(client.reviewCapturedSearch).toHaveBeenCalledExactlyOnceWith(
    profile,
    input,
  );
  expect(electron.confirm).not.toHaveBeenCalled();
  expect(client.saveAccountBinding).not.toHaveBeenCalled();
  expect(() =>
    invoke("search:captured-results", profile, { ...input, navigate: true }),
  ).toThrow();
});

const filters = {
  titles: ["Engineer"],
  employers: [],
  locations: [],
  required_keywords: ["Python"],
  excluded_keywords: [],
  remote: null,
  minimum_compensation: 120000,
  maximum_posting_age_days: null,
  maximum_travel_percent: null,
  clearance: null,
  sponsorship: null,
  industry: null,
  seniority: null,
};
const policyCommand = {
  expected_revision: 0,
  policy: {
    id: "00000000-0000-4000-8000-000000000003",
    profile_id: profile,
    account_binding_id: bid,
    account_binding_revision: 4,
    portal: "LINKEDIN",
    enabled: false,
    saved_search_url: "https://www.linkedin.com/jobs/search?keywords=python",
    greenhouse_board_token: null,
    max_pages: 1,
    max_results: 20,
    filters,
  },
};
it("preserves exact query and binding revision for a reviewed saved policy", async () => {
  client.getSearchConfiguration.mockResolvedValue({
    bindings: [{ binding, revision: 4 }],
    policies: [],
  });
  electron.confirm.mockResolvedValue({ response: 1 });
  await invoke("search:policy", profile, policyCommand);
  expect(client.saveSearchPolicy).toHaveBeenCalledExactlyOnceWith(
    profile,
    policyCommand,
  );
  expect(electron.confirm).toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({
      detail: expect.stringContaining("keywords=python"),
    }),
  );
});
it.each([
  { ...policyCommand.policy, account_binding_revision: 3 },
  { ...policyCommand.policy, portal: "INDEED" },
  { ...policyCommand.policy, saved_search_url: "https://www.indeed.com/jobs" },
  { ...policyCommand.policy, max_pages: 11 },
  { ...policyCommand.policy, filters: { ...filters, remote: "true" } },
  {
    ...policyCommand.policy,
    filters: { ...filters, minimum_compensation: -1 },
  },
])("rejects policy scope or filter changes before review", async (policy) => {
  client.getSearchConfiguration.mockResolvedValue({
    bindings: [{ binding, revision: 4 }],
    policies: [],
  });
  await expect(
    invoke("search:policy", profile, { ...policyCommand, policy }),
  ).rejects.toThrow();
  expect(electron.confirm).not.toHaveBeenCalled();
  expect(client.saveSearchPolicy).not.toHaveBeenCalled();
});
