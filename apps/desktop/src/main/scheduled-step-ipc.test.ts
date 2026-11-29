import type { IpcMainInvokeEvent } from "electron";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type {
  FullApplicationAssessment,
  FullApplicationStepApproval,
  ScheduledStepContext,
  ScheduledStepGrantRequest,
} from "@job-apply-pro/contracts";
import {
  registerScheduledStepIpc,
  scheduleReviewedStep,
} from "./scheduled-step-ipc.js";
const { handlers, showMessageBox } = vi.hoisted(() => ({
  handlers: new Map<
    string,
    (event: IpcMainInvokeEvent, ...args: unknown[]) => Promise<unknown>
  >(),
  showMessageBox: vi.fn(),
}));
vi.mock("electron", () => ({
  ipcMain: {
    handle: (
      name: string,
      fn: (event: IpcMainInvokeEvent, ...args: unknown[]) => Promise<unknown>,
    ) => handlers.set(name, fn),
  },
  BrowserWindow: { fromWebContents: () => ({ isDestroyed: () => false }) },
  dialog: { showMessageBox },
}));
const profile = "8a96e090-8995-49ba-b4b2-25c8da75c7b6",
  runId = "6f3cf568-ec3b-4d8c-bccb-49ca1db4bb35",
  schedule = "25e6f3c5-075e-4da3-99d9-56f9d4c97d25",
  grantId = "d01a4801-9c44-498f-983a-854445f9f6d7";
const page = "a".repeat(32),
  hash = "b".repeat(64);
const approval: FullApplicationStepApproval = {
  application_id: "app-1",
  run_id: runId,
  control_key: "email",
  action: "REVIEW_FIELD",
  review_page_fingerprint: page,
  plan_review_fingerprint: hash,
  field_approval: {
    binding_id: "binding-1",
    review_page_fingerprint: page,
    confirmation_phrase: "EXECUTE APPROVED FIELD",
  },
};
const plan = {
  supported: true,
  execution_authorized: false,
  portal: "LINKEDIN",
  origin: "https://www.linkedin.com",
  page_fingerprint: page,
  review_fingerprint: hash,
  controls: [{ control_key: "email", action: "REVIEW_FIELD" }],
} as FullApplicationAssessment;
const context: ScheduledStepContext = {
  profile_id: profile,
  source_review_fingerprint: hash,
  configuration: {
    execution_available: false,
    execution_mode: "OFFLINE_ONLY",
    summaries: [],
    budget: { profile_id: profile, revision: 2, max_dispatches_per_utc_day: 3 },
    schedules: [
      {
        revision: 4,
        policy: {
          id: schedule,
          profile_id: profile,
          enabled: true,
          time_zone: "America/Chicago",
          hour: 9,
          minute: 15,
          weekdays: [0, 1, 2, 3, 4],
          max_catch_up_days: 1,
          max_jobs_per_run: 3,
        },
      },
    ],
  },
};
const request: ScheduledStepGrantRequest = {
  id: grantId,
  profile_id: profile,
  schedule_id: schedule,
  schedule_revision: 4,
  budget_revision: 2,
  source_review_fingerprint: hash,
  approval,
  expires_at: "2026-11-12T00:00:00Z",
  confirmation_phrase: "AUTHORIZE THIS SCHEDULED STEP",
};
const grant = {
  request,
  revision: 1,
  revoked: false,
  canonical_identity: hash,
  issued_at: "2026-11-05T00:00:00Z",
};
const frame = {},
  event = {
    sender: { isDestroyed: () => false, mainFrame: frame },
    senderFrame: frame,
  } as unknown as IpcMainInvokeEvent;
const client = {
  getScheduledStepPolling: vi.fn(),
  setScheduledStepPolling: vi.fn(),
  getScheduledStepContext: vi.fn(),
  createScheduledStepGrant: vi.fn(),
  listScheduledStepGrants: vi.fn(),
  listScheduledStepReports: vi.fn(),
  revokeScheduledStepGrant: vi.fn(),
  runScheduledStepDue: vi.fn(),
  previewFullApplication: vi.fn(),
};
beforeEach(() => {
  for (const mock of Object.values(client)) mock.mockReset();
  showMessageBox.mockReset().mockResolvedValue({ response: 0 });
  client.getScheduledStepPolling.mockResolvedValue({
    enabled: false,
    revision: 1,
    available: true,
    requires_open_app: true,
    final_submission_supported: false,
    active_step_count: 0,
    last_error: null,
  });
  client.setScheduledStepPolling.mockImplementation(async (input) => ({
    enabled: input.enabled,
    revision: input.expected_revision + 1,
    available: true,
    requires_open_app: true,
    final_submission_supported: false,
    active_step_count: 0,
    last_error: null,
  }));
  client.getScheduledStepContext.mockResolvedValue(context);
  client.previewFullApplication.mockResolvedValue(plan);
  client.createScheduledStepGrant.mockImplementation(
    async (_profile, value) => ({ ...grant, request: value }),
  );
  client.listScheduledStepGrants.mockResolvedValue([grant]);
  client.listScheduledStepReports.mockResolvedValue([]);
  client.revokeScheduledStepGrant.mockResolvedValue({
    ...grant,
    revision: 2,
    revoked: true,
  });
  client.runScheduledStepDue.mockResolvedValue({
    grant_id: grantId,
    occurrence_id: "due",
    status: "VERIFIED_CAPTURE_REQUIRED",
    submission_attempted: false,
    submission_confirmed: false,
    observed_at: "2026-11-05T00:00:00Z",
  });
  registerScheduledStepIpc(client);
});
describe("explicit scheduled-step native authorization", () => {
  it("requires explicit cancel-default opt-in with open-app and restart disclosures", async () => {
    const invoke = () =>
      handlers.get("scheduled-steps:polling-set")!(event, true, 1);
    expect(await invoke()).toBeNull();
    expect(client.setScheduledStepPolling).not.toHaveBeenCalled();
    showMessageBox.mockResolvedValueOnce({ response: 1 });
    await invoke();
    expect(client.setScheduledStepPolling).toHaveBeenCalledExactlyOnceWith({
      enabled: true,
      expected_revision: 1,
      confirmation_phrase: "ENABLE SCHEDULED STEP POLLING",
    });
    const detail = showMessageBox.mock.calls[1]![1].detail as string;
    expect(detail).toContain("all profiles");
    expect(detail).toContain("keep the app open");
    expect(detail).toContain("disabled on app restart");
    await expect(
      handlers.get("scheduled-steps:polling-set")!(event, true, 2),
    ).rejects.toThrow("changed");
    await expect(
      handlers.get("scheduled-steps:polling-set")!(
        event,
        true,
        1,
        "ENABLE SCHEDULED STEP POLLING",
      ),
    ).rejects.toThrow(TypeError);
  });
  it("discloses that disable cannot undo in-flight steps", async () => {
    client.getScheduledStepPolling.mockResolvedValueOnce({
      enabled: true,
      revision: 2,
      available: true,
      requires_open_app: true,
      final_submission_supported: false,
      active_step_count: 1,
      last_error: null,
    });
    showMessageBox.mockResolvedValueOnce({ response: 1 });
    await handlers.get("scheduled-steps:polling-set")!(event, false, 2);
    expect(client.setScheduledStepPolling).toHaveBeenCalledExactlyOnceWith({
      enabled: false,
      expected_revision: 2,
      confirmation_phrase: "DISABLE SCHEDULED STEP POLLING",
    });
    expect(showMessageBox.mock.calls[0]![1].detail).toContain(
      "does not cancel or undo",
    );
  });
  it("cancel does not save any approval", async () => {
    expect(
      await scheduleReviewedStep(client, event, approval, plan),
    ).toBeNull();
    expect(client.createScheduledStepGrant).not.toHaveBeenCalled();
    expect(client.runScheduledStepDue).not.toHaveBeenCalled();
  });
  it.each([1, 2])(
    "saves only unchanged approval after explicit expiry choice %s",
    async (choice) => {
      showMessageBox.mockResolvedValueOnce({ response: choice });
      const before = Date.now();
      await scheduleReviewedStep(client, event, approval, plan);
      expect(showMessageBox).toHaveBeenNthCalledWith(
        1,
        expect.anything(),
        expect.objectContaining({
          defaultId: 0,
          cancelId: 0,
          detail: expect.stringContaining("eligible immediately"),
        }),
      );
      const detail = showMessageBox.mock.calls[0]![1].detail as string;
      expect(detail).toContain("America/Chicago");
      expect(detail).toContain(plan.origin);
      expect(detail).toContain(profile);
      expect(detail).toContain("One use only");
      expect(client.createScheduledStepGrant).toHaveBeenCalledOnce();
      const [target, value] = client.createScheduledStepGrant.mock.calls[0]!;
      expect(target).toBe(profile);
      expect(value.approval).toEqual(approval);
      expect(value.confirmation_phrase).toBe("AUTHORIZE THIS SCHEDULED STEP");
      expect(value.schedule_revision).toBe(4);
      expect(value.budget_revision).toBe(2);
      expect(Date.parse(value.expires_at)).toBeGreaterThanOrEqual(
        before + (choice === 1 ? 1 : 7) * 86400000,
      );
      expect(client.runScheduledStepDue).not.toHaveBeenCalled();
    },
  );
  it("refuses missing schedule and altered returned approval", async () => {
    client.getScheduledStepContext.mockResolvedValueOnce({
      ...context,
      configuration: { ...context.configuration, schedules: [] },
    });
    await expect(
      scheduleReviewedStep(client, event, approval, plan),
    ).rejects.toThrow("enable a schedule");
    expect(showMessageBox).not.toHaveBeenCalled();
    showMessageBox.mockResolvedValueOnce({ response: 1 });
    client.createScheduledStepGrant.mockImplementationOnce(
      async (_profile, value) => ({
        ...grant,
        request: {
          ...value,
          approval: {
            ...approval,
            field_approval: {
              ...approval.field_approval,
              binding_id: "different",
            },
          },
        },
      }),
    );
    await expect(
      scheduleReviewedStep(client, event, approval, plan),
    ).rejects.toThrow("differs");
  });
  it("requires native confirmation and exact revision before explicit run-due", async () => {
    const invoke = () =>
      handlers.get("scheduled-steps:run-due")!(event, profile, grantId, 1);
    expect(await invoke()).toBeNull();
    expect(client.runScheduledStepDue).not.toHaveBeenCalled();
    showMessageBox.mockResolvedValueOnce({ response: 1 });
    await invoke();
    expect(client.runScheduledStepDue).toHaveBeenCalledExactlyOnceWith(
      profile,
      { grant_id: grantId, expected_revision: 1 },
    );
    expect(showMessageBox.mock.calls[1]![1].detail).toContain(
      "eligible immediately",
    );
    await expect(
      handlers.get("scheduled-steps:run-due")!(event, profile, grantId, 2),
    ).rejects.toThrow("changed");
  });
  it("revokes only the exact current profile grant", async () => {
    showMessageBox.mockResolvedValueOnce({ response: 1 });
    await handlers.get("scheduled-steps:revoke")!(event, profile, grantId, 1);
    expect(client.revokeScheduledStepGrant).toHaveBeenCalledExactlyOnceWith(
      profile,
      { grant_id: grantId, expected_revision: 1 },
    );
    await expect(
      handlers.get("scheduled-steps:revoke")!(event, profile, grantId, 1, {
        approval,
      }),
    ).rejects.toThrow(TypeError);
  });
  it("does not retry uncertain admission", async () => {
    showMessageBox.mockResolvedValueOnce({ response: 1 });
    client.runScheduledStepDue.mockRejectedValueOnce(new Error("Uncertain"));
    await expect(
      handlers.get("scheduled-steps:run-due")!(event, profile, grantId, 1),
    ).rejects.toThrow("Uncertain");
    expect(client.runScheduledStepDue).toHaveBeenCalledTimes(1);
  });
});
