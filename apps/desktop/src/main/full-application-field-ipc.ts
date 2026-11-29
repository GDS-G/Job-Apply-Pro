import { scheduleReviewedStep } from "./scheduled-step-ipc.js";
import { BrowserWindow, dialog, ipcMain } from "electron";
import type { BackendClient } from "./backend-client.js";
import { assertPlanningSender } from "./application-planning-ipc.js";
import {
  withReviewedStep,
  requireStepPlan,
  requireStepResult,
  stepText,
  validateStepApproval,
} from "./full-application-step.js";
export function registerFullApplicationFieldIpc(
  client: Pick<
    BackendClient,
    | "listApplicationFieldBindings"
    | "previewFullApplication"
    | "executeFullApplicationStep"
    | "getScheduledStepContext"
    | "createScheduledStepGrant"
  >,
): void {
  ipcMain.handle(
    "portals:execute-application-field",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      if (args.length !== 6)
        throw new TypeError("Invalid reviewed field request.");
      const runId = stepText(args[0], "uuid");
      const bindingId = stepText(args[1], "id");
      const fingerprint = stepText(args[2], "page");
      const greenhouseFingerprint =
        args[3] === null ? null : stepText(args[3], "hash");
      const applicationId = stepText(args[4], "id");
      const controlKey = stepText(args[5], "key");
      return withReviewedStep(runId, async () => {
        const bindings =
          await client.listApplicationFieldBindings(applicationId);
        const matches = bindings.filter(
          (b) =>
            b.id === bindingId &&
            b.application_id === applicationId &&
            b.control_key === controlKey &&
            b.page_fingerprint === fingerprint &&
            b.binding_source === "USER_CONFIRMED",
        );
        if (matches.length !== 1)
          throw new Error(
            "The existing approved binding changed. Capture and review again.",
          );
        const binding = matches[0]!;
        const plan = await client.previewFullApplication(runId, fingerprint);
        requireStepPlan(plan, fingerprint, controlKey, "REVIEW_FIELD");
        if (
          binding.portal !== plan.portal ||
          (plan.portal === "GREENHOUSE"
            ? plan.greenhouse_form?.review_fingerprint !== greenhouseFingerprint
            : greenhouseFingerprint !== null)
        )
          throw new Error(
            "The existing approved field does not match this plan.",
          );
        const owner = BrowserWindow.fromWebContents(event.sender)!;
        const result = await dialog.showMessageBox(owner, {
          type: "warning",
          title: "Populate this exact approved field?",
          message:
            "One reviewed answer will be entered into the currently observed field.",
          detail: `Application: ${applicationId}\nControl: ${controlKey}\nApproved binding: ${bindingId}\nAnswer revision: ${binding.answer_revision}\nPage: ${fingerprint}\nFull application plan: ${plan.review_fingerprint}\nThe backend rejects changed answers, controls, legal attestations, uploads, signatures, custom widgets and final submission. Capture the current page before another step.`,
          buttons: [
            "Cancel",
            "Populate exact approved field",
            "Schedule this exact step...",
          ],
          defaultId: 0,
          cancelId: 0,
          noLink: true,
        });
        if (result.response !== 1 && result.response !== 2) return null;
        const command = {
          application_id: applicationId,
          run_id: runId,
          control_key: controlKey,
          action: "REVIEW_FIELD" as const,
          review_page_fingerprint: fingerprint,
          plan_review_fingerprint: plan.review_fingerprint,
          field_approval: {
            binding_id: bindingId,
            review_page_fingerprint: fingerprint,
            greenhouse_form_review_fingerprint: greenhouseFingerprint,
            confirmation_phrase: "EXECUTE APPROVED FIELD",
          },
        };
        validateStepApproval(command);
        if (result.response === 2)
          return scheduleReviewedStep(client, event, command, plan);
        const executed = await client.executeFullApplicationStep(command);
        requireStepResult(executed, command);
        return executed.field_execution;
      });
    },
  );
}
