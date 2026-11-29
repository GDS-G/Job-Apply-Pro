import { dialog, ipcMain } from "electron";
import type { LinkedInLocalSaveInput } from "@job-apply-pro/contracts";
import type { BackendClient } from "./backend-client.js";

function saveInput(args: unknown[]): LinkedInLocalSaveInput {
  const value = args[0];
  const keys = [
    "run_id",
    "workflow_id",
    "profile_id",
    "browser_session_id",
    "page_fingerprint",
  ];
  if (
    args.length !== 1 ||
    typeof value !== "object" ||
    value === null ||
    Array.isArray(value) ||
    ![Object.prototype, null].includes(Object.getPrototypeOf(value))
  ) {
    throw new TypeError("Reviewed LinkedIn local save input is invalid.");
  }
  const actual = Reflect.ownKeys(value);
  if (
    actual.length !== keys.length ||
    actual.some((key) => typeof key !== "string" || !keys.includes(key))
  ) {
    throw new TypeError("Reviewed LinkedIn local save input is invalid.");
  }
  const input = value as Record<string, unknown>;
  for (const name of keys) {
    const text = input[name];
    if (
      typeof text !== "string" ||
      !text ||
      text !== text.trim() ||
      text.length > 100 ||
      /[\u0000-\u001f\u007f-\u009f]/.test(text)
    ) {
      throw new TypeError("Reviewed LinkedIn local save input is invalid.");
    }
  }
  for (const name of ["run_id", "browser_session_id"]) {
    if (
      !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(
        input[name] as string,
      )
    ) {
      throw new TypeError("Reviewed LinkedIn capture identifiers are invalid.");
    }
  }
  if (!/^[a-f0-9]{32}$/.test(input.page_fingerprint as string)) {
    throw new TypeError("Reviewed LinkedIn page fingerprint is invalid.");
  }
  return input as unknown as LinkedInLocalSaveInput;
}

export function registerLinkedInImportIpc(
  client: Pick<
    BackendClient,
    "listWorkflows" | "reviewLinkedInSavedSource" | "importLinkedInJob"
  >,
): void {
  ipcMain.handle(
    "discovery:linkedin-save-reviewed",
    async (_event, ...args) => {
      const input = saveInput(args);
      try {
        const workflow = (await client.listWorkflows()).find(
          (item) => item.workflow_id === input.workflow_id,
        );
        if (!workflow || workflow.profile_id !== input.profile_id) {
          throw new Error(
            "The selected workflow and candidate profile disagree.",
          );
        }
        const source = await client.reviewLinkedInSavedSource(input.run_id);
        if (
          source.source_kind !== "linkedin-reviewed" ||
          source.capture.run_id !== input.run_id ||
          source.capture.workflow_id !== input.workflow_id ||
          source.capture.browser_session_id !== input.browser_session_id ||
          source.capture.page_fingerprint !== input.page_fingerprint ||
          !/^[a-f0-9]{64}$/.test(source.content_fingerprint)
        ) {
          throw new Error(
            "The current capture does not match the reviewed posting.",
          );
        }
        const decision = await dialog.showMessageBox({
          type: "question",
          title: "Save reviewed LinkedIn job locally",
          message: `${source.title} at ${source.employer}`,
          detail: `Source: ${source.source_url}\nCandidate: ${workflow.candidate_display_name}\n\nSave this exact source as an immutable local job and application workspace. Requirements, eligibility and resume selection still need review. No LinkedIn application will be opened or submitted.`,
          buttons: ["Cancel", "Save locally"],
          defaultId: 0,
          cancelId: 0,
          noLink: true,
        });
        if (decision.response !== 1) return null;
        const { run_id, ...capture } = input;
        const result = await client.importLinkedInJob(run_id, {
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
          ) {
            throw new Error(
              "The local saved job result could not be verified.",
            );
          }
        }
        return result;
      } catch {
        throw new Error(
          "Reviewed LinkedIn local save could not be confirmed. Refresh local workflows and capture the current posting before retrying.",
        );
      }
    },
  );
}
