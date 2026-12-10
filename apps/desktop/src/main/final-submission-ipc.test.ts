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
import {
  registerFinalSubmissionIpc,
  finalReviewFingerprint,
} from "./final-submission-ipc.js";
import {
  workflow,
  ready,
  targetRun,
  answer,
} from "../test-fixtures/application-authority.js";
import {
  finalPreview,
  finalReceipt,
} from "../test-fixtures/final-submission.js";
const frame = {},
  event = {
    sender: { isDestroyed: () => false, mainFrame: frame },
    senderFrame: frame,
  };
const input = {
  application_id: ready.application_id,
  profile_id: ready.profile_id,
  run_id: targetRun.id,
  review_id: "d3a25865-f812-4c6b-a186-6c3ea186b01e",
};
const client = {
  getJobReadiness: vi.fn(),
  listWorkflows: vi.fn(),
  listApplicationAnswers: vi.fn(),
  getEmployerHandoffState: vi.fn(),
  listSupervisedPortalRuns: vi.fn(),
  previewFinalSubmission: vi.fn(),
  submitFinalApplication: vi.fn(),
  listFinalSubmissions: vi.fn(),
  reconcileFinalSubmission: vi.fn(),
};
let preview = finalPreview();
function seal() {
  preview.summary_fingerprint = finalReviewFingerprint({
    text: preview.summary_text,
  });
  const { review_fingerprint: _r, notice: _n, ...payload } = preview;
  preview.review_fingerprint = finalReviewFingerprint(payload);
}
function invoke(
  channel = "submit-reviewed",
  value: unknown = {
    ...input,
    expected_review_fingerprint: preview.review_fingerprint,
  },
  sender: unknown = event,
) {
  return electron.handlers.get("final-submission:" + channel)!(sender, value);
}
beforeEach(() => {
  vi.resetAllMocks();
  electron.handlers.clear();
  electron.owner.mockReturnValue({ isDestroyed: () => false });
  electron.confirm.mockResolvedValue({ response: 0 });
  preview = finalPreview();
  seal();
  client.getJobReadiness.mockResolvedValue(ready);
  client.listWorkflows.mockResolvedValue([workflow]);
  client.listApplicationAnswers.mockResolvedValue([answer]);
  client.getEmployerHandoffState.mockResolvedValue({
    application_id: ready.application_id,
    bindings: [],
  });
  client.listSupervisedPortalRuns.mockResolvedValue([targetRun]);
  client.previewFinalSubmission.mockImplementation(async () =>
    structuredClone(preview),
  );
  client.submitFinalApplication.mockResolvedValue(finalReceipt);
  client.listFinalSubmissions.mockResolvedValue([finalReceipt]);
  client.reconcileFinalSubmission.mockResolvedValue({
    ...finalReceipt,
    status: "CONFIRMED",
  });
  registerFinalSubmissionIpc(client);
});
it("defaults to Cancel with exact account, job, document and answer disclosure", async () => {
  expect(await invoke()).toBeNull();
  expect(electron.confirm).toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({
      defaultId: 0,
      cancelId: 0,
      detail: expect.stringContaining(
        preview.context.account_context_fingerprint,
      ),
    }),
  );
  const detail = electron.confirm.mock.calls[0]![1].detail;
  for (const text of [
    preview.context.origin,
    preview.identity.external_id,
    preview.document_name,
    answer.answer,
    "Never retry",
  ])
    expect(detail).toContain(text);
  expect(client.submitFinalApplication).not.toHaveBeenCalled();
});
it("revalidates exact content before one backend admission", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  expect(await invoke()).toEqual(finalReceipt);
  expect(client.previewFinalSubmission).toHaveBeenCalledTimes(2);
  expect(client.submitFinalApplication).toHaveBeenCalledExactlyOnceWith(
    input.application_id,
    {
      ...preview.request,
      expected_review_fingerprint: preview.review_fingerprint,
      confirmation_phrase: "SUBMIT THIS EXACT APPLICATION",
    },
  );
});
it("keeps review line breaks and tabs while removing control and bidi characters", async () => {
  preview.summary_text = "First\tvalue\nSecond\u0000\u0085\u202erow";
  seal();
  expect(await invoke()).toBeNull();
  const detail = electron.confirm.mock.calls[0]![1].detail;
  expect(detail).toContain("First\tvalue\nSecond   row");
  expect(client.submitFinalApplication).not.toHaveBeenCalled();
});
it("rejects subframes and extra keys without opening a dialog", async () => {
  await expect(
    invoke("preview", input, { ...event, senderFrame: {} }),
  ).rejects.toThrow();
  await expect(invoke("preview", { ...input, extra: true })).rejects.toThrow();
  expect(electron.confirm).not.toHaveBeenCalled();
});
it("rejects preview fingerprint or saved answer mismatches", async () => {
  preview.answers[0]!.value = "Changed";
  seal();
  await expect(invoke()).rejects.toThrow();
  expect(client.submitFinalApplication).not.toHaveBeenCalled();
});
it("invalidates content changed while native confirmation is open", async () => {
  electron.confirm.mockImplementation(async () => {
    preview.summary_text += " changed";
    seal();
    return { response: 1 };
  });
  await expect(invoke()).rejects.toThrow();
  expect(client.submitFinalApplication).not.toHaveBeenCalled();
});
it("cancels pending review and prevents repeated dispatch", async () => {
  let finish!: (value: { response: number }) => void;
  electron.confirm.mockReturnValue(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const pending = invoke();
  await vi.waitFor(() => expect(electron.confirm).toHaveBeenCalledTimes(1));
  await expect(invoke()).rejects.toThrow("already open");
  await invoke("cancel-review", input);
  finish({ response: 1 });
  await expect(pending).rejects.toThrow();
  expect(client.submitFinalApplication).not.toHaveBeenCalled();
});
it("never automatically retries a failed submission", async () => {
  electron.confirm.mockResolvedValue({ response: 1 });
  client.submitFinalApplication.mockRejectedValue(new Error("Interrupted"));
  await expect(invoke()).rejects.toThrow("No retry");
  expect(client.submitFinalApplication).toHaveBeenCalledTimes(1);
});
it("reconciles only an owned receipt without any submit call", async () => {
  const scope = {
    application_id: input.application_id,
    profile_id: input.profile_id,
  };
  expect(
    await invoke("reconcile", {
      ...scope,
      receipt_id: finalReceipt.receipt_id,
    }),
  ).toMatchObject({ status: "CONFIRMED" });
  client.listFinalSubmissions.mockResolvedValue([]);
  await expect(
    invoke("reconcile", { ...scope, receipt_id: finalReceipt.receipt_id }),
  ).rejects.toThrow();
  expect(client.submitFinalApplication).not.toHaveBeenCalled();
  expect(client.reconcileFinalSubmission).toHaveBeenCalledTimes(1);
});
