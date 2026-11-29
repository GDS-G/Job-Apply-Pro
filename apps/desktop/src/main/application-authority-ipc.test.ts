import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ApplicationAuthorityApproval } from "@job-apply-pro/contracts";
import {
  answer,
  context,
  input,
  grant,
  browserSession,
  workflow,
  ready,
  targetRun,
} from "../test-fixtures/application-authority.js";
import { binding } from "../test-fixtures/employer-handoff.js";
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
import {
  applicationContextFingerprint,
  registerApplicationAuthorityIpc,
} from "./application-authority-ipc.js";
const client = {
  listWorkflows: vi.fn(),
  getJobReadiness: vi.fn(),
  listSupervisedPortalRuns: vi.fn(),
  listBrowserSessions: vi.fn(),
  listApplicationAnswers: vi.fn(),
  getEmployerHandoffState: vi.fn(),
  listApplicationAuthorities: vi.fn(),
  previewApplicationAuthority: vi.fn(),
  approveApplicationAuthority: vi.fn(),
  listApplicationAuthoritySteps: vi.fn(),
  revokeApplicationAuthority: vi.fn(),
  runApplicationAuthority: vi.fn(),
};
const frame = {},
  event = {
    sender: { isDestroyed: () => false, mainFrame: frame },
    senderFrame: frame,
  };
let currentGrant = grant(applicationContextFingerprint(context));
const scoped = {
  application_id: input.application_id,
  profile_id: input.profile_id,
};
const command = () => ({
  ...scoped,
  review_id: input.review_id,
  authorization_id: currentGrant.id,
  expected_revision: currentGrant.revision,
});
const invoke = (
  op = "approve-reviewed",
  value: unknown = input,
  sender: unknown = event,
) => electron.handlers.get(`application-authority:${op}`)!(sender, value);
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  electron.owner.mockReturnValue({ isDestroyed: () => false });
  electron.confirm.mockResolvedValue({ response: 0 });
  currentGrant = grant(applicationContextFingerprint(context));
  client.listWorkflows.mockResolvedValue([workflow]);
  client.getJobReadiness.mockResolvedValue(structuredClone(ready));
  client.listSupervisedPortalRuns.mockResolvedValue([targetRun]);
  client.listBrowserSessions.mockResolvedValue([browserSession()]);
  client.listApplicationAnswers.mockResolvedValue([structuredClone(answer)]);
  client.previewApplicationAuthority.mockResolvedValue(
    structuredClone(context),
  );
  client.getEmployerHandoffState.mockResolvedValue({
    application_id: input.application_id,
    read_only: true,
    bindings: [],
  });
  client.listApplicationAuthorities.mockResolvedValue([currentGrant]);
  client.listApplicationAuthoritySteps.mockResolvedValue([]);
  client.approveApplicationAuthority.mockImplementation(
    async (_id: string, body: ApplicationAuthorityApproval) => ({
      ...currentGrant,
      request: body.authorization,
    }),
  );
  client.revokeApplicationAuthority.mockImplementation(async () => ({
    ...currentGrant,
    status: "REVOKED",
    revision: 2,
  }));
  client.runApplicationAuthority.mockResolvedValue({
    authorization_id: currentGrant.id,
    verified_steps: 1,
    status: "REVIEW_REQUIRED",
    reason: "FINAL_REVIEW",
    last_receipt_id: "receipt",
    submitted: false,
  });
  registerApplicationAuthorityIpc(client);
});
describe("bounded native application authority", () => {
  it("defaults to Cancel and names exact candidate, origin, pins, budgets, expiry and holds", async () => {
    expect(await invoke()).toBeNull();
    expect(client.approveApplicationAuthority).not.toHaveBeenCalled();
    expect(client.runApplicationAuthority).not.toHaveBeenCalled();
    const options = electron.confirm.mock.calls[0]![1];
    expect(options).toMatchObject({
      defaultId: 0,
      cancelId: 0,
      buttons: ["Cancel", "Authorize this application"],
    });
    for (const text of [
      workflow.candidate_display_name,
      workflow.title,
      workflow.employer,
      context.origin,
      context.document_version_id!,
      context.document_sha256!,
      "first_name",
      "revision 2",
      "Maximum 40 steps, 0 navigation steps, 600 seconds",
      "Expires",
      "Final submission is NEVER authorized",
      "pinned immutable resume upload",
      "critically sensitive",
    ])
      expect(options.detail).toContain(text);
  });
  it("creates only the exact fresh reviewed authority and never runs on approval", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    const result = await invoke();
    expect(result).toMatchObject({ status: "ACTIVE", context });
    expect(client.previewApplicationAuthority).toHaveBeenCalledTimes(2);
    expect(client.approveApplicationAuthority).toHaveBeenCalledExactlyOnceWith(
      input.application_id,
      expect.objectContaining({
        run_id: context.run_id,
        answer_ids: [answer.id],
        destination_binding_id: null,
        destination_binding_revision: null,
        authorization: expect.objectContaining({
          expected_context_fingerprint: applicationContextFingerprint(context),
          final_submission: "SEPARATE_REVIEW_REQUIRED",
          confirmation_phrase: "AUTHORIZE THIS APPLICATION",
          max_navigation_steps: 0,
        }),
      }),
    );
    expect(client.runApplicationAuthority).not.toHaveBeenCalled();
  });
  it.each([
    null,
    [],
    { ...input, final_submission: "ALLOW" },
    { ...input, expected_context_fingerprint: "a".repeat(64) },
    { ...input, max_steps: 101 },
    { ...input, max_steps: "40" },
    { ...input, max_navigation_steps: -1 },
    { ...input, max_navigation_steps: 21 },
    { ...input, max_run_seconds: 3601 },
    { ...input, expires_in_minutes: 10081 },
    { ...input, expires_in_minutes: 0 },
    { ...input, answer_ids: [] },
    { ...input, answer_ids: [answer.id, answer.id] },
    { ...input, destination_binding_id: "binding" },
    { ...input, profile_id: "bad id" },
  ])(
    "rejects malformed or overbroad requests before reads: %j",
    async (value) => {
      await expect(invoke("approve-reviewed", value)).rejects.toThrow();
      expect(client.listWorkflows).not.toHaveBeenCalled();
      expect(electron.confirm).not.toHaveBeenCalled();
    },
  );
  it("rejects subframes before reads", async () => {
    await expect(
      invoke("approve-reviewed", input, { ...event, senderFrame: {} }),
    ).rejects.toThrow();
    expect(client.listWorkflows).not.toHaveBeenCalled();
  });
  it.each([
    "application_id",
    "profile_id",
    "workflow_id",
    "job_id",
    "run_id",
    "browser_session_id",
    "source_fingerprint",
    "document_version_id",
    "origin",
    "profile_name",
    "engine",
    "portal",
    "browser_context_id",
    "account_context_fingerprint",
    "current_url_fingerprint",
  ])("rejects preview mismatch %s", async (field) => {
    client.previewApplicationAuthority.mockResolvedValue({
      ...context,
      [field]: "other",
    });
    await expect(invoke()).rejects.toThrow();
    expect(electron.confirm).not.toHaveBeenCalled();
    expect(client.approveApplicationAuthority).not.toHaveBeenCalled();
  });
  it.each([
    "application_id",
    "profile_id",
    "workflow_id",
    "status",
    "supported",
    "selection_review",
  ])("rejects stale readiness %s", async (field) => {
    client.getJobReadiness.mockResolvedValue({ ...ready, [field]: null });
    await expect(invoke()).rejects.toThrow();
    expect(client.previewApplicationAuthority).not.toHaveBeenCalled();
  });
  it.each([
    "status",
    "reuse_permission",
    "revision",
    "canonical_field",
    "application_id",
    "profile_id",
    "job_id",
    "answer",
  ])("rejects changed/unapproved answer %s", async (field) => {
    client.listApplicationAnswers.mockResolvedValue([
      { ...answer, [field]: null },
    ]);
    await expect(invoke()).rejects.toThrow();
    expect(electron.confirm).not.toHaveBeenCalled();
  });
  it("rejects stale account observation", async () => {
    const s = browserSession();
    s.observation!.observed_at = new Date(Date.now() - 121000).toISOString();
    client.listBrowserSessions.mockResolvedValue([s]);
    await expect(invoke()).rejects.toThrow();
  });
  it("rejects extra context fields rather than hashing an expanded permission", async () => {
    client.previewApplicationAuthority.mockResolvedValue({
      ...context,
      allow_submit: true,
    });
    await expect(invoke()).rejects.toThrow();
  });
  it("does not approve after the window closes during its modal", async () => {
    electron.confirm.mockImplementation(async () => {
      electron.owner.mockReturnValue({ isDestroyed: () => true });
      return { response: 1 };
    });
    await expect(invoke()).rejects.toThrow();
    expect(client.approveApplicationAuthority).not.toHaveBeenCalled();
  });
  it("fences dismissed renderer reviews before a positive native response", async () => {
    electron.confirm.mockImplementation(async () => {
      await invoke("cancel-review", { ...scoped, review_id: input.review_id });
      return { response: 1 };
    });
    await expect(invoke()).rejects.toThrow();
    expect(client.approveApplicationAuthority).not.toHaveBeenCalled();
  });
  it("does not allow another sender to cancel a review", async () => {
    electron.confirm.mockImplementation(async () => {
      const f = {};
      await invoke(
        "cancel-review",
        { ...scoped, review_id: input.review_id },
        { sender: { isDestroyed: () => false, mainFrame: f }, senderFrame: f },
      );
      return { response: 1 };
    });
    expect(await invoke()).toMatchObject({ status: "ACTIVE" });
  });
  it("blocks a candidate change after native confirmation", async () => {
    electron.confirm.mockImplementation(async () => {
      client.listWorkflows.mockResolvedValue([
        { ...workflow, profile_id: "other" },
      ]);
      return { response: 1 };
    });
    await expect(invoke()).rejects.toThrow();
    expect(client.approveApplicationAuthority).not.toHaveBeenCalled();
  });
  it.each([
    "current_url_fingerprint",
    "evidence_fingerprint",
    "readiness_fingerprint",
    "document_sha256",
  ])("rechecks %s after the modal", async (field) => {
    electron.confirm.mockImplementation(async () => {
      client.previewApplicationAuthority.mockResolvedValue({
        ...context,
        [field]: "9".repeat(64),
      });
      return { response: 1 };
    });
    await expect(invoke()).rejects.toThrow();
    expect(client.approveApplicationAuthority).not.toHaveBeenCalled();
  });
  it("requires an already active, exact employer binding and never fabricates approval", async () => {
    const c = {
      ...context,
      destination_binding_id: binding.id,
      destination_binding_revision: 2,
    };
    client.previewApplicationAuthority.mockResolvedValue(c);
    const b = { ...binding, status: "ACTIVE", revision: 2 };
    client.getEmployerHandoffState.mockResolvedValue({
      application_id: input.application_id,
      read_only: true,
      bindings: [b],
    });
    expect(
      await invoke("approve-reviewed", {
        ...input,
        destination_binding_id: binding.id,
        destination_binding_revision: 2,
      }),
    ).toBeNull();
    client.getEmployerHandoffState.mockResolvedValue({
      application_id: input.application_id,
      read_only: true,
      bindings: [{ ...b, revision: 3 }],
    });
    await expect(
      invoke("approve-reviewed", {
        ...input,
        destination_binding_id: binding.id,
        destination_binding_revision: 2,
      }),
    ).rejects.toThrow();
  });
  it("blocks overlapping approve/run/revoke for one application", async () => {
    let resolve!: (v: { response: number }) => void;
    electron.confirm.mockImplementation(
      () =>
        new Promise((r) => {
          resolve = r;
        }),
    );
    const first = invoke();
    await vi.waitFor(() => expect(electron.confirm).toHaveBeenCalledOnce());
    for (const op of ["run-reviewed", "revoke-reviewed"])
      await expect(
        invoke(op, {
          ...command(),
          review_id: "e3a25865-f812-4c6b-a186-6c3ea186b01e",
        }),
      ).rejects.toThrow("already open");
    resolve({ response: 0 });
    expect(await first).toBeNull();
  });
  it("never retries uncertain approval", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    client.approveApplicationAuthority.mockRejectedValue(
      Error("lost response"),
    );
    await expect(invoke()).rejects.toThrow("No automatic retry");
    expect(client.approveApplicationAuthority).toHaveBeenCalledOnce();
  });
  it("rejects returned authority with changed budgets", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    client.approveApplicationAuthority.mockImplementation(
      async (_id, body: ApplicationAuthorityApproval) => ({
        ...currentGrant,
        request: { ...body.authorization, max_steps: 100 },
      }),
    );
    await expect(invoke()).rejects.toThrow();
  });
  it("loads authority and steps read-only with no dialog or effects", async () => {
    expect(await invoke("list", scoped)).toEqual([currentGrant]);
    expect(
      await invoke("steps", { ...scoped, authorization_id: currentGrant.id }),
    ).toEqual([]);
    expect(electron.confirm).not.toHaveBeenCalled();
  });
  it("rejects cross-application list results", async () => {
    client.listApplicationAuthorities.mockResolvedValue([
      { ...currentGrant, context: { ...context, profile_id: "other" } },
    ]);
    await expect(invoke("list", scoped)).rejects.toThrow();
  });
  it("runs only after a separate explicit native confirmation", async () => {
    expect(await invoke("run-reviewed", command())).toBeNull();
    expect(client.runApplicationAuthority).not.toHaveBeenCalled();
    electron.confirm.mockResolvedValue({ response: 1 });
    expect(await invoke("run-reviewed", command())).toMatchObject({
      submitted: false,
      verified_steps: 1,
    });
    expect(client.runApplicationAuthority).toHaveBeenCalledExactlyOnceWith(
      input.application_id,
      currentGrant.id,
      1,
    );
  });
  it("holds an expired grant without browser effects", async () => {
    currentGrant.request.expires_at = new Date(Date.now() - 1000).toISOString();
    currentGrant.issued_at = currentGrant.updated_at = new Date(
      Date.now() - 3600_000,
    ).toISOString();
    await expect(invoke("run-reviewed", command())).rejects.toThrow();
    expect(client.runApplicationAuthority).not.toHaveBeenCalled();
  });
  it("does not mistake submitted output for a safe run", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    client.runApplicationAuthority.mockResolvedValue({
      authorization_id: currentGrant.id,
      verified_steps: 1,
      status: "REVIEW_REQUIRED",
      reason: "FINAL_REVIEW",
      last_receipt_id: null,
      submitted: true,
    });
    await expect(invoke("run-reviewed", command())).rejects.toThrow();
    expect(client.runApplicationAuthority).toHaveBeenCalledOnce();
  });
  it("revokes exactly once and permits revocation even when readiness is stale", async () => {
    electron.confirm.mockResolvedValue({ response: 1 });
    client.getJobReadiness.mockResolvedValue({ ...ready, status: "STALE" });
    expect(await invoke("revoke-reviewed", command())).toMatchObject({
      status: "REVOKED",
      revision: 2,
    });
    expect(client.revokeApplicationAuthority).toHaveBeenCalledExactlyOnceWith(
      input.application_id,
      currentGrant.id,
      1,
    );
    expect(client.previewApplicationAuthority).not.toHaveBeenCalled();
  });
  it("fences a revoke modal cancelled on candidate switch", async () => {
    electron.confirm.mockImplementation(async () => {
      await invoke("cancel-review", { ...scoped, review_id: input.review_id });
      return { response: 1 };
    });
    await expect(invoke("revoke-reviewed", command())).rejects.toThrow();
    expect(client.revokeApplicationAuthority).not.toHaveBeenCalled();
  });
  it("matches Python ensure_ascii canonical JSON", () => {
    const c = {
      profile_name: "résumé 😀",
      revision: 2,
      answers: [],
    } as unknown as typeof context;
    expect(applicationContextFingerprint(c)).toBe(
      "b600e8d42ecb853a943b87190bcd19df13aafe29372e8f47636c393cc5a80ad1",
    );
  });
  it("canonical fingerprints are key-order stable and Unicode is safely pinned", () => {
    const c = { ...context, profile_name: "résumé 😀" };
    expect(applicationContextFingerprint(c)).toEqual(
      applicationContextFingerprint(
        Object.fromEntries(Object.entries(c).reverse()) as typeof c,
      ),
    );
    expect(applicationContextFingerprint(c)).not.toEqual(
      applicationContextFingerprint(context),
    );
  });
});

describe("verified authority continuations", () => {
  function continued() {
    currentGrant.request.max_navigation_steps = 2;
    currentGrant.revision = 2;
    currentGrant.continuations = [
      {
        prior_revision: 1,
        receipt_id: "next-receipt",
        browser_action_id: "native-action",
        action_fingerprint: "a".repeat(64),
        from_context_fingerprint: applicationContextFingerprint(context),
        from_page_fingerprint: "1".repeat(32),
        to_page_fingerprint: "2".repeat(32),
        current_url_fingerprint: "e".repeat(64),
        destination_binding_revision: null,
      },
    ];
    return { ...context, current_url_fingerprint: "e".repeat(64) };
  }
  it("accepts unchanged original approval with a bounded derived runtime revision", async () => {
    continued();
    expect(await invoke("list", scoped)).toEqual([currentGrant]);
    expect(currentGrant.context).toEqual(context);
    expect(electron.confirm).not.toHaveBeenCalled();
  });
  it.each([
    "budget",
    "revision",
    "context",
    "binding",
    "same-page",
    "extra",
    "duplicate",
    "null",
  ])("rejects malformed or expanded continuation: %s", async (change) => {
    continued();
    const link = currentGrant.continuations![0]!;
    if (change === "budget") currentGrant.request.max_navigation_steps = 0;
    else if (change === "revision") currentGrant.revision = 3;
    else if (change === "context")
      link.from_context_fingerprint = "0".repeat(64);
    else if (change === "binding") link.destination_binding_revision = 2;
    else if (change === "same-page")
      link.to_page_fingerprint = link.from_page_fingerprint;
    else if (change === "extra")
      Object.assign(link, { origin: "https://other.example.com" });
    else {
      currentGrant.continuations!.push({ ...link });
      currentGrant.revision = 3;
    }
    await expect(invoke("list", scoped)).rejects.toThrow();
    expect(client.runApplicationAuthority).not.toHaveBeenCalled();
  });
  it("validates each receipt against its historical effective context", async () => {
    const effective = continued();
    const receipts = [
      {
        id: "old",
        authorization_id: currentGrant.id,
        authorization_revision: 1,
        context_fingerprint: applicationContextFingerprint(context),
        state: "VERIFIED",
      },
      {
        id: "new",
        authorization_id: currentGrant.id,
        authorization_revision: 2,
        context_fingerprint: applicationContextFingerprint(effective),
        state: "VERIFIED",
      },
    ];
    client.listApplicationAuthoritySteps.mockResolvedValue(receipts);
    expect(
      await invoke("steps", { ...scoped, authorization_id: currentGrant.id }),
    ).toEqual(receipts);
    receipts[1]!.context_fingerprint = applicationContextFingerprint(context);
    await expect(
      invoke("steps", { ...scoped, authorization_id: currentGrant.id }),
    ).rejects.toThrow();
  });
  it("revalidates the effective context while showing original approval for another run", async () => {
    const effective = continued();
    client.previewApplicationAuthority.mockResolvedValue(effective);
    const browser = browserSession();
    browser.observation!.authority_context!.current_url_fingerprint =
      effective.current_url_fingerprint;
    client.listBrowserSessions.mockResolvedValue([browser]);
    electron.confirm.mockResolvedValue({ response: 1 });
    expect(await invoke("run-reviewed", command())).toMatchObject({
      submitted: false,
    });
    expect(client.runApplicationAuthority).toHaveBeenCalledWith(
      input.application_id,
      currentGrant.id,
      2,
    );
    expect(electron.confirm.mock.calls[0]![1].detail).toContain(
      "Runtime revision: 2",
    );
    expect(electron.confirm.mock.calls[0]![1].detail).toContain(
      context.current_url_fingerprint,
    );
  });
  it("revokes a derived grant without altering original approval or continuation history", async () => {
    continued();
    electron.confirm.mockResolvedValue({ response: 1 });
    client.revokeApplicationAuthority.mockImplementation(async () => ({
      ...currentGrant,
      status: "REVOKED",
      revision: 3,
    }));
    expect(await invoke("revoke-reviewed", command())).toMatchObject({
      status: "REVOKED",
      revision: 3,
    });
  });
});
