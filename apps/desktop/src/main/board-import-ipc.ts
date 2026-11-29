import { BrowserWindow, dialog, ipcMain } from "electron";
import type { BoardLocalSaveInput, PortalKind } from "@job-apply-pro/contracts";
import type { BackendClient } from "./backend-client.js";
import { assertPlanningSender } from "./application-planning-ipc.js";
import { stepText } from "./full-application-step.js";
const sourceKinds: Partial<Record<PortalKind, string>> = {
  LINKEDIN: "linkedin-reviewed",
  INDEED: "indeed-reviewed",
  DICE: "dice-reviewed",
  CAREERBUILDER: "careerbuilder-reviewed",
  MONSTER: "monster-reviewed",
  GLASSDOOR: "glassdoor-reviewed",
  ZIPRECRUITER: "ziprecruiter-reviewed",
};
function inputValue(args: unknown[]): BoardLocalSaveInput {
  const value = args[0],
    keys = [
      "run_id",
      "workflow_id",
      "profile_id",
      "browser_session_id",
      "page_fingerprint",
    ];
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
    throw new TypeError("Invalid reviewed board save input.");
  const input = value as Record<string, unknown>;
  return {
    run_id: stepText(input.run_id, "uuid"),
    browser_session_id: stepText(input.browser_session_id, "uuid"),
    workflow_id: stepText(input.workflow_id, "id"),
    profile_id: stepText(input.profile_id, "id"),
    page_fingerprint: stepText(input.page_fingerprint, "page"),
  };
}
function display(value: string): string {
  return [...value]
    .map((c) => (c.charCodeAt(0) < 32 ? " " : c))
    .join("")
    .slice(0, 500);
}
export function registerBoardImportIpc(
  client: Pick<
    BackendClient,
    | "listWorkflows"
    | "listSupervisedPortalRuns"
    | "reviewBoardSavedSource"
    | "importBoardJob"
  >,
): void {
  const pending = new Set<string>();
  ipcMain.handle(
    "discovery:board-save-reviewed",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const input = inputValue(args);
      if (pending.has(input.run_id))
        throw new Error("A local save is already being reviewed.");
      pending.add(input.run_id);
      try {
        const workflow = (await client.listWorkflows()).find(
          (w) =>
            w.workflow_id === input.workflow_id &&
            w.profile_id === input.profile_id,
        );
        const run = (await client.listSupervisedPortalRuns()).find(
          (r) =>
            r.id === input.run_id &&
            r.workflow_id === input.workflow_id &&
            r.browser_session_id === input.browser_session_id &&
            r.page_fingerprint === input.page_fingerprint,
        );
        if (
          !workflow ||
          !run ||
          !sourceKinds[run.portal] ||
          run.state !== "AWAITING_USER" ||
          run.intervention_reasons.length !== 1 ||
          run.intervention_reasons[0] !== "USER_TAKEOVER"
        )
          throw new Error("Current workflow/profile/capture changed.");
        const source = await client.reviewBoardSavedSource(input.run_id);
        if (
          source.source_kind !== sourceKinds[run.portal] ||
          source.source_url !== run.current_url ||
          source.capture.run_id !== input.run_id ||
          source.capture.workflow_id !== input.workflow_id ||
          source.capture.browser_session_id !== input.browser_session_id ||
          source.capture.page_fingerprint !== input.page_fingerprint ||
          !Number.isFinite(Date.parse(source.capture.captured_at)) ||
          !/^[a-f0-9]{64}$/.test(source.content_fingerprint)
        )
          throw new Error("Current saved source changed.");
        assertPlanningSender(event);
        const owner = BrowserWindow.fromWebContents(event.sender)!;
        const decision = await dialog.showMessageBox(owner, {
          type: "question",
          title: "Save this reviewed board job locally?",
          message: `${display(source.title)} at ${display(source.employer)}`,
          detail: `Portal: ${run.portal}\nSource: ${display(source.source_url)}\nCandidate: ${display(workflow.candidate_display_name)}\nCaptured: ${source.capture.captured_at}\n\nSave this exact backend-reviewed source as an immutable local job and application workspace. Requirements, eligibility and resume selection still need review. No browser application will be opened or submitted.`,
          buttons: ["Cancel", "Save board job locally"],
          defaultId: 0,
          cancelId: 0,
          noLink: true,
        });
        if (decision.response !== 1) return null;
        assertPlanningSender(event);
        const { run_id, ...capture } = input;
        const result = await client.importBoardJob(run_id, {
          ...capture,
          content_fingerprint: source.content_fingerprint,
        });
        if (result.outcome === "IMPORTED" || result.outcome === "EXISTING") {
          if (
            !result.application ||
            !result.job ||
            !result.workflow ||
            result.job.source !== source.source_kind ||
            result.job.external_id !== source.external_id ||
            result.job.source_url !== source.source_url ||
            result.job.description_hash !== source.description_hash ||
            result.job.title !== source.title ||
            result.job.employer !== source.employer ||
            result.job.location !== source.location ||
            result.application.job_id !== result.job.id ||
            result.application.id !== result.workflow.application_id ||
            result.application.workflow_id !== result.workflow.workflow_id ||
            result.application.profile_id !== input.profile_id ||
            result.workflow.profile_id !== input.profile_id
          )
            throw new Error("Saved result did not match source and profile.");
        }
        if (
          !["IMPORTED", "EXISTING", "STALE_REVIEW", "SOURCE_CHANGED"].includes(
            result.outcome,
          )
        )
          throw new Error("Unknown local save result");
        return result;
      } catch {
        throw new Error(
          "Reviewed board save could not be confirmed. Refresh local workflows and capture the current posting before retrying.",
        );
      } finally {
        pending.delete(input.run_id);
      }
    },
  );
}
