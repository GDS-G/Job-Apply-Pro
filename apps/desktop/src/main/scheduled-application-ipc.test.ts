import { beforeEach, expect, it, vi } from "vitest";
import {
  scheduledGrant,
  scheduledReview,
  reviewId,
} from "../test-fixtures/scheduled-application.js";
const electron = vi.hoisted(() => ({
  handlers: new Map<string, (...args: unknown[]) => Promise<unknown>>(),
  owner: vi.fn(),
  confirm: vi.fn(),
}));
vi.mock("electron", () => ({
  ipcMain: {
    handle: (name: string, fn: (...args: unknown[]) => Promise<unknown>) =>
      electron.handlers.set(name, fn),
  },
  BrowserWindow: { fromWebContents: electron.owner },
  dialog: { showMessageBox: electron.confirm },
}));
import { registerScheduledApplicationIpc } from "./scheduled-application-ipc.js";
const client = {
  listScheduledApplications: vi.fn(),
  previewScheduledApplication: vi.fn(),
  approveScheduledApplication: vi.fn(),
  revokeScheduledApplication: vi.fn(),
};
const frame = {},
  event = {
    sender: { id: 9, mainFrame: frame, isDestroyed: () => false },
    senderFrame: frame,
  };
let review = scheduledReview("33333333-3333-4333-8333-333333333333");
const input = () => ({
  profile_id: review.preview.profile_id,
  application_id: review.preview.application_id,
  review_id: reviewId,
  schedule_id: review.preview.schedule.policy.id,
  authorization_id: review.preview.authorization.id,
  expected_authorization_revision: 1,
});
const invoke = (
  kind: string,
  value: unknown = input(),
  sender: unknown = event,
) => electron.handlers.get(`scheduled-applications:${kind}`)!(sender, value);
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  review = scheduledReview("33333333-3333-4333-8333-333333333333");
  electron.owner.mockReturnValue({ isDestroyed: () => false });
  electron.confirm.mockResolvedValue({ response: 0 });
  client.previewScheduledApplication.mockResolvedValue(review);
  client.approveScheduledApplication.mockResolvedValue(scheduledGrant(review));
  client.listScheduledApplications.mockResolvedValue([scheduledGrant(review)]);
  registerScheduledApplicationIpc(client);
});
it("defaults to cancellation and creates no scheduled grant", async () => {
  expect(await invoke("approve")).toBeNull();
  expect(client.approveScheduledApplication).not.toHaveBeenCalled();
  expect(electron.confirm.mock.calls[0]![1]).toMatchObject({
    defaultId: 0,
    cancelId: 0,
  });
});
it("freshly reviews twice before sending exact native schedule authority", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  expect(await invoke("approve")).toMatchObject({ state: "PENDING" });
  expect(client.previewScheduledApplication).toHaveBeenCalledTimes(2);
  expect(client.approveScheduledApplication).toHaveBeenCalledExactlyOnceWith(
    review.preview.profile_id,
    review.preview.application_id,
    {
      schedule_id: review.preview.schedule.policy.id,
      authorization_id: review.preview.authorization.id,
      expected_authorization_revision: 1,
      expected_review_fingerprint: review.review_fingerprint,
      confirmation_phrase: "AUTHORIZE THIS SCHEDULED APPLICATION",
    },
  );
  expect(electron.confirm.mock.calls[0]![1].detail).toContain(
    "No final submission or automatic retry",
  );
});
it("cannot inject a renderer fingerprint or submit authority", async () => {
  await expect(
    invoke("approve", {
      ...input(),
      expected_review_fingerprint: "f".repeat(64),
    }),
  ).rejects.toThrow();
  expect(client.previewScheduledApplication).not.toHaveBeenCalled();
});
it("holds changed journal or occurrence after modal", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  client.previewScheduledApplication
    .mockResolvedValueOnce(review)
    .mockResolvedValueOnce({
      ...review,
      preview: { ...review.preview, steps_fingerprint: "0".repeat(64) },
    });
  await expect(invoke("approve")).rejects.toThrow(/changed/);
  expect(client.approveScheduledApplication).not.toHaveBeenCalled();
});
it("cancels pending review on UI cleanup", async () => {
  electron.confirm.mockImplementation(async () => {
    await invoke("cancel-review", {
      profile_id: review.preview.profile_id,
      application_id: review.preview.application_id,
      review_id: reviewId,
    });
    return { response: 1 };
  });
  await expect(invoke("approve")).rejects.toThrow(/cancelled/);
  expect(client.approveScheduledApplication).not.toHaveBeenCalled();
});
it("rejects cross-candidate context and non-main-frame callers", async () => {
  client.previewScheduledApplication.mockResolvedValue({
    ...review,
    preview: { ...review.preview, profile_id: "other" },
  });
  await expect(invoke("approve")).rejects.toThrow();
  await expect(
    invoke("approve", input(), { ...event, senderFrame: {} }),
  ).rejects.toThrow(/main frame/);
  expect(electron.confirm).not.toHaveBeenCalled();
});
it("revokes exact pending grant without refreshing browser context", async () => {
  const grant = scheduledGrant(review);
  electron.confirm.mockResolvedValue({ response: 1 });
  client.revokeScheduledApplication.mockResolvedValue({
    ...grant,
    revision: 2,
    state: "REVOKED",
  });
  const result = await invoke("revoke", {
    profile_id: review.preview.profile_id,
    application_id: review.preview.application_id,
    review_id: reviewId,
    grant_id: grant.id,
    expected_revision: 1,
  });
  expect(result).toMatchObject({ state: "REVOKED" });
  expect(client.previewScheduledApplication).not.toHaveBeenCalled();
});
it("does not retry an uncertain approval response", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  client.approveScheduledApplication.mockRejectedValue(
    new Error("transport interrupted"),
  );
  await expect(invoke("approve")).rejects.toThrow(/transport/);
  expect(client.approveScheduledApplication).toHaveBeenCalledTimes(1);
});
