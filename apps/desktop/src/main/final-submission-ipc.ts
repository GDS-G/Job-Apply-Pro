import { createHash } from "node:crypto";
import {
  BrowserWindow,
  dialog,
  ipcMain,
  type IpcMainInvokeEvent,
} from "electron";
import type { ApplicationAuthorityScope } from "@job-apply-pro/contracts";
import type {
  FinalSubmissionApproval,
  FinalSubmissionPreview,
  FinalSubmissionRequest,
  FinalSubmissionResult,
  FinalSubmissionReviewInput,
} from "../../../../packages/contracts/src/final-submission.js";
import type { BackendClient } from "./backend-client.js";
import { assertPlanningSender } from "./application-planning-ipc.js";
import { stepText } from "./full-application-step.js";

type Client = Pick<
  BackendClient,
  | "getJobReadiness"
  | "listWorkflows"
  | "listApplicationAnswers"
  | "getEmployerHandoffState"
  | "listSupervisedPortalRuns"
> & {
  previewFinalSubmission(
    id: string,
    request: FinalSubmissionRequest,
  ): Promise<FinalSubmissionPreview>;
  submitFinalApplication(
    id: string,
    approval: FinalSubmissionApproval,
  ): Promise<FinalSubmissionResult>;
  listFinalSubmissions(id: string): Promise<FinalSubmissionResult[]>;
  reconcileFinalSubmission(
    id: string,
    receipt: string,
  ): Promise<FinalSubmissionResult>;
};

function canonical(value: unknown): string {
  if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
  if (value !== null && typeof value === "object")
    return (
      "{" +
      Object.keys(value)
        .sort()
        .map(
          (k) =>
            canonical(k) +
            ":" +
            canonical((value as Record<string, unknown>)[k]),
        )
        .join(",") +
      "}"
    );
  const text = JSON.stringify(value);
  if (text === undefined) throw new Error("Invalid final review payload.");
  return text.replace(
    /[\u007f-\uffff]/g,
    (c) => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"),
  );
}
export function finalReviewFingerprint(value: unknown): string {
  return createHash("sha256").update(canonical(value), "utf8").digest("hex");
}
function record(args: unknown[], keys: string[]): Record<string, unknown> {
  const value = args[0];
  if (
    args.length !== 1 ||
    !value ||
    typeof value !== "object" ||
    Array.isArray(value) ||
    ![Object.prototype, null].includes(Object.getPrototypeOf(value)) ||
    Reflect.ownKeys(value).length !== keys.length ||
    Reflect.ownKeys(value).some(
      (k) => typeof k !== "string" || !keys.includes(k),
    )
  )
    throw new TypeError("One exact final review request is required.");
  return value as Record<string, unknown>;
}
const scopeKeys = ["application_id", "profile_id"];
const reviewKeys = [...scopeKeys, "run_id", "review_id"];
function scope(raw: Record<string, unknown>): ApplicationAuthorityScope {
  return {
    application_id: stepText(raw.application_id, "id"),
    profile_id: stepText(raw.profile_id, "id"),
  };
}
function review(raw: Record<string, unknown>): FinalSubmissionReviewInput {
  return {
    ...scope(raw),
    run_id: stepText(raw.run_id, "id"),
    review_id: stepText(raw.review_id, "uuid"),
  };
}
function display(value: string): string {
  return value.replace(/[\p{Cc}\u202a-\u202e\u2066-\u2069]/gu, (character) =>
    character === "\t" || character === "\n" ? character : " ",
  );
}
function result(
  value: FinalSubmissionResult,
  s: ApplicationAuthorityScope,
): FinalSubmissionResult {
  if (
    value.application_id !== s.application_id ||
    !["DISPATCHING", "UNCERTAIN", "CONFIRMED"].includes(value.status)
  )
    throw new Error("Final receipt belongs to another application.");
  stepText(value.receipt_id, "uuid");
  return value;
}
export function registerFinalSubmissionIpc(client: Client): void {
  const pending = new Map<
    string,
    {
      sender: IpcMainInvokeEvent["sender"];
      scope: FinalSubmissionReviewInput;
      cancelled: boolean;
    }
  >();
  const busy = new Set<string>();
  async function owned(s: ApplicationAuthorityScope) {
    const rows = (await client.listWorkflows()).filter(
      (w) =>
        w.application_id === s.application_id && w.profile_id === s.profile_id,
    );
    if (rows.length !== 1)
      throw new Error("Selected candidate or application changed.");
    return rows[0]!;
  }
  async function current(s: FinalSubmissionReviewInput) {
    const w = await owned(s);
    const ready = await client.getJobReadiness(s.application_id);
    if (
      ready.application_id !== s.application_id ||
      ready.profile_id !== s.profile_id ||
      ready.workflow_id !== w.workflow_id ||
      ready.status !== "READY"
    )
      throw new Error("Current application readiness is required.");
    const [answers, handoff, runs] = await Promise.all([
      client.listApplicationAnswers(s.application_id),
      client.getEmployerHandoffState(s.application_id),
      client.listSupervisedPortalRuns(),
    ]);
    if (
      answers.length < 1 ||
      answers.length > 100 ||
      answers.some(
        (a) =>
          a.application_id !== s.application_id ||
          a.profile_id !== s.profile_id ||
          a.job_id !== ready.job_id ||
          !["REVIEWED", "PROMOTED"].includes(a.status),
      )
    )
      throw new Error(
        "Review every exact application answer before final submission.",
      );
    const matching = runs.filter(
      (r) => r.id === s.run_id && r.workflow_id === w.workflow_id,
    );
    if (matching.length !== 1)
      throw new Error("Select the original current application run.");
    const bindings = handoff.bindings.filter(
      (b) => b.run_id === s.run_id && b.status === "ACTIVE",
    );
    if (handoff.application_id !== s.application_id || bindings.length > 1)
      throw new Error("Reviewed destination is ambiguous.");
    const binding = bindings[0];
    const request: FinalSubmissionRequest = {
      run_id: s.run_id,
      answer_ids: answers.map((a) => a.id).sort(),
      destination_binding_id: binding?.id ?? null,
      destination_binding_revision: binding?.revision ?? null,
    };
    const p = await client.previewFinalSubmission(s.application_id, request);
    const { review_fingerprint, notice: _notice, ...payload } = p;
    if (
      p.context.application_id !== s.application_id ||
      p.context.profile_id !== s.profile_id ||
      p.context.workflow_id !== w.workflow_id ||
      p.context.job_id !== ready.job_id ||
      p.context.run_id !== s.run_id ||
      p.context.browser_session_id !== matching[0]!.browser_session_id ||
      canonical(p.request) !== canonical(request) ||
      !/^[a-f0-9]{64}$/.test(review_fingerprint) ||
      finalReviewFingerprint(payload) !== review_fingerprint ||
      finalReviewFingerprint({ text: p.summary_text }) !==
        p.summary_fingerprint ||
      p.answers.length !== answers.length ||
      p.answers.some(
        (a) =>
          !answers.some(
            (saved) =>
              saved.id === a.answer_id &&
              saved.revision === a.revision &&
              saved.answer === a.value,
          ),
      )
    )
      throw new Error("Exact final application review changed.");
    const origin = new URL(p.context.origin);
    if (
      origin.protocol !== "https:" ||
      origin.origin !== p.context.origin ||
      origin.username ||
      origin.password
    )
      throw new Error("Final review requires one exact HTTPS destination.");
    return { preview: p, workflow: w };
  }
  ipcMain.handle(
    "final-submission:preview",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const s = review(record(args, reviewKeys));
      const { preview } = await current(s);
      assertPlanningSender(event);
      return preview;
    },
  );
  ipcMain.handle("final-submission:list", async (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    const s = scope(record(args, scopeKeys));
    await owned(s);
    return (await client.listFinalSubmissions(s.application_id)).map((r) =>
      result(r, s),
    );
  });
  ipcMain.handle(
    "final-submission:cancel-review",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const s = review(record(args, reviewKeys));
      const token = pending.get(s.review_id);
      if (
        token &&
        token.sender === event.sender &&
        canonical(token.scope) === canonical(s)
      )
        token.cancelled = true;
      return null;
    },
  );
  ipcMain.handle(
    "final-submission:submit-reviewed",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const raw = record(args, [...reviewKeys, "expected_review_fingerprint"]);
      const s = review(raw);
      if (
        typeof raw.expected_review_fingerprint !== "string" ||
        !/^[a-f0-9]{64}$/.test(raw.expected_review_fingerprint)
      )
        throw new Error("Exact reviewed final application is required.");
      if (busy.has(s.application_id) || pending.has(s.review_id))
        throw new Error("A final review is already open.");
      const token = { sender: event.sender, scope: s, cancelled: false };
      busy.add(s.application_id);
      pending.set(s.review_id, token);
      const check = () => {
        assertPlanningSender(event);
        if (token.cancelled) throw new Error("Final review was dismissed.");
      };
      try {
        const { preview: p, workflow: w } = await current(s);
        check();
        if (p.review_fingerprint !== raw.expected_review_fingerprint)
          throw new Error("Final review changed.");
        const detail = display(
          "Candidate: " +
            w.candidate_display_name +
            " (" +
            p.context.profile_id +
            ")\n" +
            "Job: " +
            p.identity.title +
            " at " +
            p.identity.employer +
            " [" +
            p.identity.external_id +
            "]\n" +
            "Destination: " +
            p.context.origin +
            "\nBrowser profile: " +
            p.context.profile_name +
            "\nAccount fingerprint: " +
            p.context.account_context_fingerprint +
            "\nDocument: " +
            p.document_name +
            " [" +
            p.context.document_version_id +
            "]" +
            "\nDocument SHA-256: " +
            p.context.document_sha256 +
            "\n\nReviewed answers:\n" +
            p.answers.map((a) => a.question + ": " + a.value).join("\n\n") +
            "\n\nVisible final summary:\n" +
            p.summary_text +
            "\n\nOne final submission only. Approval is consumed even if confirmation is missing. Never retry an uncertain submission.",
        );
        if (detail.length > 20000)
          throw new Error(
            "This final review is too long for a complete native confirmation; review manually.",
          );
        const response = await dialog.showMessageBox(
          BrowserWindow.fromWebContents(event.sender)!,
          {
            type: "warning",
            title: "Submit this exact application",
            message:
              "Send this reviewed application to " +
              display(p.context.origin) +
              "?",
            detail,
            buttons: ["Cancel", "Submit this exact application"],
            defaultId: 0,
            cancelId: 0,
            noLink: true,
          },
        );
        check();
        if (response.response !== 1) return null;
        const fresh = await current(s);
        check();
        if (fresh.preview.review_fingerprint !== p.review_fingerprint)
          throw new Error("Final review changed during confirmation.");
        return result(
          await client.submitFinalApplication(s.application_id, {
            ...p.request,
            expected_review_fingerprint: p.review_fingerprint,
            confirmation_phrase: "SUBMIT THIS EXACT APPLICATION",
          }),
          s,
        );
      } catch {
        throw new Error(
          "Final submission needs review. Check recorded receipts before proceeding; an outcome may be uncertain. No retry was made.",
        );
      } finally {
        pending.delete(s.review_id);
        busy.delete(s.application_id);
      }
    },
  );
  ipcMain.handle(
    "final-submission:reconcile",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const raw = record(args, [...scopeKeys, "receipt_id"]),
        s = scope(raw);
      const receipt = stepText(raw.receipt_id, "uuid");
      await owned(s);
      const records = await client.listFinalSubmissions(s.application_id);
      if (
        !records.some(
          (r) =>
            r.receipt_id === receipt && r.application_id === s.application_id,
        )
      )
        throw new Error("Exact recorded final submission is required.");
      assertPlanningSender(event);
      return result(
        await client.reconcileFinalSubmission(s.application_id, receipt),
        s,
      );
    },
  );
}
