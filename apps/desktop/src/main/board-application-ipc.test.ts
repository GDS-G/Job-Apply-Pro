import { beforeEach, expect, it, vi } from "vitest";
const electron = vi.hoisted(() => ({
  handlers: new Map<string, (...args: unknown[]) => Promise<unknown>>(),
  confirm: vi.fn(),
  owner: vi.fn(),
}));
vi.mock("electron", () => ({
  ipcMain: {
    handle: (name: string, fn: (...args: unknown[]) => Promise<unknown>) =>
      electron.handlers.set(name, fn),
  },
  dialog: { showMessageBox: electron.confirm },
  BrowserWindow: { fromWebContents: electron.owner },
}));
import { registerSavedBoardLaunchIpc } from "./board-application-ipc.js";
const frame = {},
  event = {
    sender: { isDestroyed: () => false, mainFrame: frame },
    senderFrame: frame,
  };
const input = {
  application_id: "app",
  profile_id: "candidate",
  review_id: "12345678-1234-4234-8234-123456789abc",
};
const source = {
  source_kind: "dice-reviewed",
  source_url:
    "https://www.dice.com/job-detail/12345678-1234-1234-1234-123456789abc",
  external_id: "12345678-1234-1234-1234-123456789abc",
  title: "Engineer",
  employer: "Example",
  capture: {
    run_id: "source",
    browser_session_id: "session",
    workflow_id: "inspection",
  },
};
const preview = {
  policy_version: "saved-board-launch/1",
  phase: "OPEN",
  context: {
    application_id: "app",
    profile_id: "candidate",
    workflow_id: "owned",
    job_id: "job",
    source_run_id: "source",
    source_session_id: "session",
    source_workflow_id: "inspection",
    source_fingerprint: "a".repeat(64),
    document_version_id: "doc",
    document_sha256: "b".repeat(64),
    readiness_fingerprint: "c".repeat(64),
    claims_fingerprint: "d".repeat(64),
  },
  job: {
    portal: "DICE",
    canonical_url: source.source_url,
    external_id: source.external_id,
  },
  title: "Engineer",
  employer: "Example",
  run_id: "source",
  browser_session_id: "session",
  profile_name: "saved",
  engine: "chromium",
  origin: "https://www.dice.com",
  page_fingerprint: "e".repeat(32),
  browser_authority: {
    browser_context_id: "a".repeat(43),
    account_context_fingerprint: "f".repeat(64),
    current_url_fingerprint: "a".repeat(64),
  },
  control_key: "apply",
  control_label: "Easy Apply",
  review_fingerprint: "e".repeat(64),
};
const ready = {
  application_id: "app",
  profile_id: "candidate",
  workflow_id: "owned",
  job_id: "job",
  supported: true,
  status: "READY",
  source,
  source_fingerprint: "a".repeat(64),
  selection_review: { document_version_id: "doc" },
  requirements_review: {},
  qualification_review: {},
};
const session = {
  id: "session",
  workflow_id: "inspection",
  profile_name: "saved",
  engine: "chromium",
  state: "USER_TAKEOVER",
  allowed_origins: [preview.origin],
  observation: {
    page_fingerprint: preview.page_fingerprint,
    authority_context: preview.browser_authority,
  },
};
const result = {
  id: "new-run",
  workflow_id: "owned",
  browser_session_id: "new-session",
  portal: "DICE",
  allowed_origins: [preview.origin],
};
const client = {
  previewSavedBoardLaunch: vi.fn(),
  executeSavedBoardLaunch: vi.fn(),
  listWorkflows: vi.fn(),
  getJobReadiness: vi.fn(),
  listBrowserSessions: vi.fn(),
};
const invoke = (i: unknown = input, e: unknown = event) =>
  electron.handlers.get("board-launch:review")!(e, i);
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  electron.owner.mockReturnValue({ isDestroyed: () => false });
  electron.confirm.mockResolvedValue({ response: 0 });
  client.listWorkflows.mockResolvedValue([
    { application_id: "app", profile_id: "candidate", workflow_id: "owned" },
  ]);
  client.getJobReadiness.mockResolvedValue(structuredClone(ready));
  client.previewSavedBoardLaunch.mockResolvedValue(structuredClone(preview));
  client.listBrowserSessions.mockResolvedValue(structuredClone([session]));
  client.executeSavedBoardLaunch.mockResolvedValue(result);
  registerSavedBoardLaunchIpc(client);
});
it("defaults to Cancel and explains source stop and separate application ownership", async () => {
  expect(await invoke()).toBeNull();
  expect(electron.confirm).toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({
      defaultId: 0,
      cancelId: 0,
      detail: expect.stringContaining("stops the original inspection browser"),
    }),
  );
  expect(client.executeSavedBoardLaunch).not.toHaveBeenCalled();
});
it("sends only freshly derived approval after exact native review", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  expect(await invoke()).toEqual({
    application_id: "app",
    profile_id: "candidate",
    phase: "OPEN",
    run: result,
  });
  expect(client.previewSavedBoardLaunch).toHaveBeenCalledTimes(2);
  expect(client.executeSavedBoardLaunch).toHaveBeenCalledExactlyOnceWith(
    "app",
    {
      expected_review_fingerprint: preview.review_fingerprint,
      confirmation_phrase: "OPEN REVIEWED SAVED BOARD APPLICATION",
    },
  );
});
it.each([
  null,
  {},
  { ...input, url: source.source_url },
  { ...input, profile_name: "forged" },
  { ...input, review_id: "bad" },
])("rejects renderer authority %j", async (value) => {
  await expect(invoke(value)).rejects.toThrow();
  expect(client.previewSavedBoardLaunch).not.toHaveBeenCalled();
});
it("rejects another profile before showing the dialog", async () => {
  client.listWorkflows.mockResolvedValue([
    { application_id: "app", profile_id: "other", workflow_id: "owned" },
  ]);
  await expect(invoke()).rejects.toThrow();
  expect(electron.confirm).not.toHaveBeenCalled();
});
it("rejects subframes before any backend read", async () => {
  await expect(invoke(input, { ...event, senderFrame: {} })).rejects.toThrow();
  expect(client.listWorkflows).not.toHaveBeenCalled();
});
it.each(["account", "source", "document", "profile"])(
  "rechecks %s after confirmation",
  async (damage) => {
    electron.confirm.mockImplementation(async () => {
      if (damage === "account")
        client.previewSavedBoardLaunch.mockResolvedValue({
          ...preview,
          browser_authority: {
            ...preview.browser_authority,
            account_context_fingerprint: "9".repeat(64),
          },
        });
      if (damage === "source")
        client.getJobReadiness.mockResolvedValue({
          ...ready,
          source_fingerprint: "9".repeat(64),
        });
      if (damage === "document")
        client.getJobReadiness.mockResolvedValue({
          ...ready,
          selection_review: { document_version_id: "other" },
        });
      if (damage === "profile")
        client.listBrowserSessions.mockResolvedValue([
          { ...session, profile_name: "other" },
        ]);
      return { response: 1 };
    });
    await expect(invoke()).rejects.toThrow();
    expect(client.executeSavedBoardLaunch).not.toHaveBeenCalled();
  },
);
it("cancels an outstanding confirmation on selection change", async () => {
  electron.confirm.mockImplementation(async () => {
    await electron.handlers.get("board-launch:cancel")!(event, input);
    return { response: 1 };
  });
  expect(await invoke()).toBeNull();
  expect(client.executeSavedBoardLaunch).not.toHaveBeenCalled();
});
it("blocks duplicate review and does not retry a lost execution response", async () => {
  electron.confirm.mockImplementation(async () => {
    await expect(invoke()).rejects.toThrow(/already open/);
    return { response: 1 };
  });
  client.executeSavedBoardLaunch.mockRejectedValue(new Error("lost response"));
  await expect(invoke()).rejects.toThrow(/No automatic retry/);
  expect(client.executeSavedBoardLaunch).toHaveBeenCalledTimes(1);
});
