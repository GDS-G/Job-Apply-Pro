import {
  BrowserWindow,
  dialog,
  ipcMain,
  type IpcMainInvokeEvent,
} from "electron";
import type {
  BoardApplicationPreview,
  BoardApplicationReview,
} from "@job-apply-pro/contracts";
import type { BackendClient } from "./backend-client.js";
import { assertPlanningSender } from "./application-planning-ipc.js";
import { stepText } from "./full-application-step.js";

type Client = Pick<
  BackendClient,
  | "previewSavedBoardLaunch"
  | "executeSavedBoardLaunch"
  | "listWorkflows"
  | "getJobReadiness"
  | "listBrowserSessions"
>;
function input(args: unknown[]): BoardApplicationReview {
  const value = args[0];
  const keys = ["application_id", "profile_id", "review_id"];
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
    throw new Error("Invalid saved-board review request.");
  const record = value as Record<string, unknown>;
  return {
    application_id: stepText(record.application_id, "id"),
    profile_id: stepText(record.profile_id, "id"),
    review_id: stepText(record.review_id, "uuid"),
  };
}
function display(s: string): string {
  return [...s]
    .map((c) => {
      const n = c.charCodeAt(0);
      return n < 32 ||
        (n >= 127 && n <= 159) ||
        (n >= 0x202a && n <= 0x202e) ||
        (n >= 0x2066 && n <= 0x2069)
        ? " "
        : c;
    })
    .join("")
    .slice(0, 500);
}

const hash = (v: unknown) => typeof v === "string" && /^[a-f0-9]{64}$/.test(v);

export function registerSavedBoardLaunchIpc(client: Client): void {
  const busy = new Set<string>();
  const reviews = new Map<
    string,
    {
      sender: IpcMainInvokeEvent["sender"];
      cancelled: boolean;
      scope: BoardApplicationReview;
    }
  >();
  async function current(
    i: BoardApplicationReview,
  ): Promise<BoardApplicationPreview> {
    const workflows = (await client.listWorkflows()).filter(
      (w) =>
        w.application_id === i.application_id && w.profile_id === i.profile_id,
    );
    if (workflows.length !== 1)
      throw new Error("Selected candidate or application changed.");
    const workflow = workflows[0]!;
    const ready = await client.getJobReadiness(i.application_id);
    const preview = await client.previewSavedBoardLaunch(i.application_id);
    const source = ready.source;
    if (
      !source ||
      !("source_kind" in source) ||
      !source.capture ||
      ready.application_id !== i.application_id ||
      ready.profile_id !== i.profile_id ||
      ready.workflow_id !== workflow.workflow_id ||
      !ready.supported ||
      ready.status !== "READY" ||
      !ready.selection_review ||
      !ready.requirements_review ||
      !ready.qualification_review ||
      preview.policy_version !== "saved-board-launch/1" ||
      !["OPEN", "START", "READY"].includes(preview.phase) ||
      preview.context.application_id !== i.application_id ||
      preview.context.profile_id !== i.profile_id ||
      preview.context.job_id !== ready.job_id ||
      preview.context.workflow_id !== workflow.workflow_id ||
      preview.context.source_run_id !== source.capture.run_id ||
      preview.context.source_session_id !== source.capture.browser_session_id ||
      preview.context.source_workflow_id !== source.capture.workflow_id ||
      preview.context.source_fingerprint !== ready.source_fingerprint ||
      preview.context.document_version_id !==
        ready.selection_review.document_version_id ||
      preview.job.canonical_url !== source.source_url ||
      preview.job.external_id !== source.external_id ||
      preview.title !== source.title ||
      preview.employer !== source.employer ||
      ![
        preview.review_fingerprint,
        preview.context.readiness_fingerprint,
        preview.context.claims_fingerprint,
        preview.context.document_sha256,
        preview.browser_authority.account_context_fingerprint,
        preview.browser_authority.current_url_fingerprint,
      ].every(hash) ||
      !/^[A-Za-z0-9_-]{43}$/.test(
        preview.browser_authority.browser_context_id,
      ) ||
      new URL(source.source_url).origin !== preview.origin
    )
      throw new Error(
        "Current source, readiness or selected candidate changed.",
      );
    const sessions = (await client.listBrowserSessions()).filter(
      (s) => s.id === preview.browser_session_id,
    );
    const session = sessions[0];
    if (
      sessions.length !== 1 ||
      !session ||
      session.profile_name !== preview.profile_name ||
      session.engine !== preview.engine ||
      !["ACTIVE", "USER_TAKEOVER"].includes(session.state) ||
      session.workflow_id !==
        (preview.phase === "OPEN"
          ? source.capture.workflow_id
          : workflow.workflow_id) ||
      JSON.stringify(session.allowed_origins) !==
        JSON.stringify([preview.origin]) ||
      session.observation?.page_fingerprint !== preview.page_fingerprint ||
      JSON.stringify(session.observation.authority_context) !==
        JSON.stringify(preview.browser_authority)
    )
      throw new Error("Exact browser profile or account changed.");
    return preview;
  }
  ipcMain.handle("board-launch:cancel", (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    const i = input(args),
      review = reviews.get(i.review_id);
    if (
      review &&
      review.sender === event.sender &&
      JSON.stringify(i) === JSON.stringify(review.scope)
    )
      review.cancelled = true;
  });
  ipcMain.handle("board-launch:review", async (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    const i = input(args);
    if (busy.has(i.application_id) || reviews.has(i.review_id))
      throw new Error("A saved-board review is already open.");
    const review = { sender: event.sender, scope: i, cancelled: false };
    reviews.set(i.review_id, review);
    busy.add(i.application_id);
    const live = () => {
      assertPlanningSender(event);
      if (review.cancelled) throw new Error("Review cancelled.");
    };
    try {
      const before = await current(i);
      live();
      const owner = BrowserWindow.fromWebContents(event.sender)!;
      if (before.phase !== "READY") {
        const response = await dialog.showMessageBox(owner, {
          type: "warning",
          title:
            before.phase === "OPEN"
              ? "Open this saved-board application?"
              : "Start this exact board application?",
          message: `${display(before.title)} at ${display(before.employer)}`,
          detail: `Candidate: ${display(i.profile_id)}\nApplication: ${display(i.application_id)}\nJob: ${display(before.job.external_id)}\nOrigin: ${display(before.origin)}\nExisting browser profile: ${display(before.profile_name)} (${before.engine})\nAccount proof: ${before.browser_authority.account_context_fingerprint}\nSelected immutable resume: ${before.context.document_version_id}\nSHA-256: ${before.context.document_sha256}\n\n${before.phase === "OPEN" ? "This stops the original inspection browser and reopens the exact saved job using that existing account profile in a separate application-owned run. The original saved capture is preserved. Starting the application requires a second review." : `This activates only the exact non-final ${display(before.control_label ?? "launch")} control. A verified same-job application form is required before further steps.`}\nNo field entry, attachment, legal attestation or final submission is authorized.`,
          buttons: [
            "Cancel",
            before.phase === "OPEN"
              ? "Open reviewed job"
              : "Start reviewed application",
          ],
          defaultId: 0,
          cancelId: 0,
          noLink: true,
        });
        if (response.response !== 1 || review.cancelled) return null;
      }
      live();
      const after = await current(i);
      live();
      if (JSON.stringify(before) !== JSON.stringify(after))
        throw new Error("Reviewed facts changed.");
      const run = await client.executeSavedBoardLaunch(i.application_id, {
        expected_review_fingerprint: before.review_fingerprint,
        confirmation_phrase: "OPEN REVIEWED SAVED BOARD APPLICATION",
      });
      if (
        run.workflow_id !== before.context.workflow_id ||
        run.portal !== before.job.portal ||
        JSON.stringify(run.allowed_origins) !==
          JSON.stringify([before.origin]) ||
        (before.phase !== "OPEN" &&
          (run.id !== before.run_id ||
            run.browser_session_id !== before.browser_session_id))
      )
        throw new Error("Returned application run needs inspection.");
      return {
        application_id: i.application_id,
        profile_id: i.profile_id,
        phase: before.phase,
        run,
      };
    } catch {
      throw new Error(
        "Saved-board launch could not be confirmed. Refresh and inspect existing browser runs before continuing. No automatic retry was made.",
      );
    } finally {
      reviews.delete(i.review_id);
      busy.delete(i.application_id);
    }
  });
}
