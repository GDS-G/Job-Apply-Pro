import { randomUUID } from "node:crypto";
import {
  BrowserWindow,
  dialog,
  ipcMain,
  type IpcMainInvokeEvent,
} from "electron";
import type {
  FullApplicationAssessment,
  FullApplicationStepApproval,
  ScheduledStepGrant,
  ScheduledStepGrantRequest,
} from "@job-apply-pro/contracts";
import type { BackendClient } from "./backend-client.js";
import { assertPlanningSender } from "./application-planning-ipc.js";
import {
  withReviewedStep,
  requireStepPlan,
  stepText,
  validateStepApproval,
} from "./full-application-step.js";
export type ScheduledStepClient = Pick<
  BackendClient,
  "getScheduledStepContext" | "createScheduledStepGrant"
>;
function positive(value: unknown): number {
  if (!Number.isSafeInteger(value) || (value as number) < 1)
    throw new TypeError("Invalid scheduled step revision.");
  return value as number;
}
function display(value: string): string {
  return value.replace(/[\r\n\t]/g, " ").slice(0, 250);
}
export async function scheduleReviewedStep(
  client: ScheduledStepClient,
  event: IpcMainInvokeEvent,
  approval: FullApplicationStepApproval,
  plan: FullApplicationAssessment,
): Promise<null> {
  assertPlanningSender(event);
  validateStepApproval(approval);
  requireStepPlan(
    plan,
    approval.review_page_fingerprint,
    approval.control_key,
    approval.action,
  );
  if (plan.review_fingerprint !== approval.plan_review_fingerprint)
    throw new Error("The reviewed plan changed.");
  const context = await client.getScheduledStepContext(approval.application_id);
  const profileId = stepText(context.profile_id, "uuid");
  stepText(context.source_review_fingerprint, "hash");
  const budget = context.configuration.budget;
  if (
    !budget ||
    budget.profile_id !== profileId ||
    budget.max_dispatches_per_utc_day < 1
  )
    throw new Error(
      "Configure a positive dispatch budget before authorizing a scheduled step.",
    );
  positive(budget.revision);
  const schedules = context.configuration.schedules.filter(
    (s) => s.policy.enabled && s.policy.profile_id === profileId,
  );
  if (!schedules.length)
    throw new Error(
      "Configure and enable a schedule before authorizing this exact step.",
    );
  const owner = BrowserWindow.fromWebContents(event.sender)!;
  let selected = schedules[0]!;
  if (schedules.length > 1) {
    const choice = await dialog.showMessageBox(owner, {
      type: "question",
      title: "Choose this step's schedule",
      message: "Choose one existing schedule for this one-use authorization.",
      buttons: [
        "Cancel",
        ...schedules.map(
          (s) =>
            `${s.policy.hour.toString().padStart(2, "0")}:${s.policy.minute.toString().padStart(2, "0")} ${display(s.policy.time_zone)} (${s.policy.id})`,
        ),
      ],
      defaultId: 0,
      cancelId: 0,
      noLink: true,
    });
    if (!choice.response) return null;
    selected = schedules[choice.response - 1]!;
    if (!selected) throw new Error("No schedule was selected.");
  }
  stepText(selected.policy.id, "uuid");
  positive(selected.revision);
  const now = Date.now();
  const expiries = [
    new Date(now + 24 * 60 * 60 * 1000).toISOString(),
    new Date(now + 7 * 24 * 60 * 60 * 1000).toISOString(),
  ];
  const choice = await dialog.showMessageBox(owner, {
    type: "warning",
    title: "Authorize one scheduled application step?",
    message: `${approval.action} / ${approval.control_key}`,
    detail: `Application: ${approval.application_id}\nDestination origin: ${display(plan.origin)}\nProfile: ${profileId}\nSchedule: ${selected.policy.hour.toString().padStart(2, "0")}:${selected.policy.minute.toString().padStart(2, "0")} ${display(selected.policy.time_zone)}; weekdays (Monday=0): ${selected.policy.weekdays.join(", ")}\nSchedule revision: ${selected.revision}; budget revision: ${budget.revision}\nPlan: ${approval.plan_review_fingerprint}\nPage: ${approval.review_page_fingerprint}\n24-hour expiry: ${expiries[0]}\n7-day expiry: ${expiries[1]}\n\nAuthorize only this exact previously reviewed non-final step when this schedule is due, before the chosen expiry. One use only, revocable before admission. No whole-application permission or final submission. Today's scheduled time may already have passed, making the grant eligible immediately. Saving this grant does not enable polling. Execution requires an explicit Run due request or separately enabled app-wide authorized-step polling. Fresh capture/review and a new grant are required for continuation. Changed source, schedule, budget, plan or approval blocks execution.`,
    buttons: ["Cancel", "Authorize for 24 hours", "Authorize for 7 days"],
    defaultId: 0,
    cancelId: 0,
    noLink: true,
  });
  if (choice.response !== 1 && choice.response !== 2) return null;
  const request: ScheduledStepGrantRequest = {
    id: randomUUID(),
    profile_id: profileId,
    schedule_id: selected.policy.id,
    schedule_revision: selected.revision,
    budget_revision: budget.revision,
    source_review_fingerprint: context.source_review_fingerprint,
    approval,
    expires_at: expiries[choice.response - 1]!,
    confirmation_phrase: "AUTHORIZE THIS SCHEDULED STEP",
  };
  const grant = await client.createScheduledStepGrant(profileId, request);
  validateStepApproval(grant.request.approval);
  const canonical = (value: unknown): unknown => {
    if (!value || typeof value !== "object") return value;
    return Object.fromEntries(
      Object.entries(value)
        .filter(([, v]) => v != null)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([k, v]) => [k, canonical(v)]),
    );
  };
  if (
    JSON.stringify(canonical(grant.request.approval)) !==
    JSON.stringify(canonical(approval))
  )
    throw new Error(
      "Saved approval differs from the reviewed step. Refresh grants before any execution.",
    );

  if (
    grant.request.id !== request.id ||
    grant.request.profile_id !== profileId ||
    grant.request.schedule_id !== request.schedule_id ||
    grant.request.schedule_revision !== request.schedule_revision ||
    grant.request.budget_revision !== request.budget_revision ||
    grant.request.source_review_fingerprint !==
      request.source_review_fingerprint ||
    Date.parse(grant.request.expires_at) !== Date.parse(request.expires_at) ||
    grant.request.approval.plan_review_fingerprint !==
      approval.plan_review_fingerprint ||
    grant.request.approval.application_id !== approval.application_id ||
    grant.request.approval.run_id !== approval.run_id ||
    grant.request.approval.control_key !== approval.control_key ||
    grant.request.approval.action !== approval.action ||
    grant.revoked ||
    grant.revision !== 1
  )
    throw new Error(
      "Grant creation could not be verified. Refresh scheduled grants before retrying.",
    );
  await dialog.showMessageBox(owner, {
    type: "info",
    title: "One scheduled step authorized",
    message:
      "The one-use authorization is saved. If app-wide polling is enabled, this exact step may run when due.",
    detail: `Grant: ${grant.request.id}\nExpires: ${grant.request.expires_at}\nRefresh Scheduled step grants to run it when due or revoke it.`,
    buttons: ["OK"],
  });
  return null;
}
export function registerScheduledStepIpc(
  client: Pick<
    BackendClient,
    | "getScheduledStepPolling"
    | "setScheduledStepPolling"
    | "listScheduledStepGrants"
    | "listScheduledStepReports"
    | "revokeScheduledStepGrant"
    | "runScheduledStepDue"
    | "getScheduledStepContext"
    | "previewFullApplication"
  >,
): void {
  ipcMain.handle(
    "scheduled-steps:polling-status",
    (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      if (args.length) throw new TypeError("Invalid polling status request.");
      return client.getScheduledStepPolling();
    },
  );
  let pollingChangePending = false;
  ipcMain.handle(
    "scheduled-steps:polling-set",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      if (args.length !== 2 || typeof args[0] !== "boolean")
        throw new TypeError("Invalid polling update.");
      const enabled = args[0],
        revision = positive(args[1]);
      if (pollingChangePending)
        throw new Error("A polling change is already in progress.");
      pollingChangePending = true;
      try {
        const status = await client.getScheduledStepPolling();
        if (
          status.revision !== revision ||
          (enabled && !status.available) ||
          status.requires_open_app !== true ||
          status.final_submission_supported !== false
        )
          throw new Error(
            "Polling status changed or this capability is unavailable. Refresh before reviewing again.",
          );
        const owner = BrowserWindow.fromWebContents(event.sender)!;
        const decision = await dialog.showMessageBox(owner, {
          type: "warning",
          title: enabled
            ? "Enable app-wide authorized step polling?"
            : "Disable new scheduled step admissions?",
          message: enabled
            ? "Check existing exact one-use grants every 30 seconds while this app is open."
            : "Stop admitting new scheduled steps. In-flight operations may still finish.",
          detail: `Current active steps: ${status.active_step_count}\n${enabled ? "This applies to existing unexpired exact-step grants across all profiles. A schedule already due today may run immediately. Only separately authorized non-final steps can execute; no new grants, answers, credentials or final submissions are created. You must keep the app open. This is not an operating-system scheduled task and resets to disabled on app restart." : "Disabling prevents new admissions, but does not cancel or undo a step already admitted or in flight. Reports continue to record their outcomes."}`,
          buttons: [
            "Cancel",
            enabled
              ? "Enable authorized step polling"
              : "Disable new admissions",
          ],
          defaultId: 0,
          cancelId: 0,
          noLink: true,
        });
        if (decision.response !== 1) return null;
        const result = await client.setScheduledStepPolling({
          enabled,
          expected_revision: revision,
          confirmation_phrase: enabled
            ? "ENABLE SCHEDULED STEP POLLING"
            : "DISABLE SCHEDULED STEP POLLING",
        });
        if (
          result.enabled !== enabled ||
          result.revision <= revision ||
          result.requires_open_app !== true ||
          result.final_submission_supported !== false
        )
          throw new Error(
            "Polling change outcome could not be verified. Refresh status before another change.",
          );
        return result;
      } finally {
        pollingChangePending = false;
      }
    },
  );
  for (const kind of ["grants", "reports"] as const)
    ipcMain.handle(`scheduled-steps:${kind}`, (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      if (args.length !== 1)
        throw new TypeError("Invalid scheduled step request.");
      const profileId = stepText(args[0], "uuid");
      return kind === "grants"
        ? client.listScheduledStepGrants(profileId)
        : client.listScheduledStepReports(profileId);
    });
  const pending = new Set<string>();
  for (const kind of ["revoke", "run-due"] as const)
    ipcMain.handle(
      `scheduled-steps:${kind}`,
      async (event, ...args: unknown[]) => {
        assertPlanningSender(event);
        if (args.length !== 3)
          throw new TypeError("Invalid scheduled step request.");
        const profileId = stepText(args[0], "uuid"),
          grantId = stepText(args[1], "uuid"),
          revision = positive(args[2]);
        if (pending.has(grantId))
          throw new Error(
            "This scheduled grant already has an operation in progress.",
          );
        pending.add(grantId);
        try {
          const grants = await client.listScheduledStepGrants(profileId);
          const grant: ScheduledStepGrant | undefined = grants.find(
            (g) =>
              g.request.id === grantId &&
              g.request.profile_id === profileId &&
              g.revision === revision &&
              !g.revoked,
          );
          if (!grant)
            throw new Error(
              "The scheduled grant changed. Refresh and review again.",
            );
          const operate = async () => {
            let dueDetail = "";
            if (kind === "run-due") {
              validateStepApproval(grant.request.approval);
              const context = await client.getScheduledStepContext(
                grant.request.approval.application_id,
              );
              const schedule = context.configuration.schedules.find(
                (s) =>
                  s.policy.id === grant.request.schedule_id &&
                  s.revision === grant.request.schedule_revision,
              );
              if (
                context.profile_id !== profileId ||
                context.source_review_fingerprint !==
                  grant.request.source_review_fingerprint ||
                !schedule ||
                !schedule.policy.enabled ||
                context.configuration.budget?.revision !==
                  grant.request.budget_revision
              )
                throw new Error(
                  "The scheduled step context changed. Revoke and review a new grant.",
                );
              const plan = await client.previewFullApplication(
                grant.request.approval.run_id,
                grant.request.approval.review_page_fingerprint,
              );
              requireStepPlan(
                plan,
                grant.request.approval.review_page_fingerprint,
                grant.request.approval.control_key,
                grant.request.approval.action,
              );
              if (
                plan.review_fingerprint !==
                grant.request.approval.plan_review_fingerprint
              )
                throw new Error(
                  "The scheduled plan changed. Capture and review a new grant.",
                );
              dueDetail = `Destination origin: ${display(plan.origin)}\nSchedule: ${schedule.policy.hour}:${schedule.policy.minute.toString().padStart(2, "0")} ${display(schedule.policy.time_zone)}; weekdays (Monday=0): ${schedule.policy.weekdays.join(", ")}\nToday's scheduled time may already have passed. This step can be eligible immediately.\n`;
            }
            const owner = BrowserWindow.fromWebContents(event.sender)!;
            const choice = await dialog.showMessageBox(owner, {
              type: "warning",
              title:
                kind === "revoke"
                  ? "Revoke this exact step grant?"
                  : "Run this one scheduled step if due?",
              message: `${grant.request.approval.action} / ${grant.request.approval.control_key}`,
              detail: `Application: ${grant.request.approval.application_id}\nProfile: ${profileId}\n${dueDetail}Grant: ${grantId}\nExpires: ${grant.request.expires_at}\n${kind === "revoke" ? "Revocation prevents future admission. It cannot undo a step already admitted or executed." : "The backend rechecks this exact one-use authorization, schedule, source, plan and budget. It may perform this single non-final operation if due. No final submission or automatic retry. Capture and review again before any continuation."}`,
              buttons: [
                "Cancel",
                kind === "revoke" ? "Revoke grant" : "Run exact due step",
              ],
              defaultId: 0,
              cancelId: 0,
              noLink: true,
            });
            if (choice.response !== 1) return null;
            const command = { grant_id: grantId, expected_revision: revision };
            if (kind === "revoke") {
              const result = await client.revokeScheduledStepGrant(
                profileId,
                command,
              );
              if (
                result.request.id !== grantId ||
                result.request.profile_id !== profileId ||
                !result.revoked ||
                result.revision <= revision
              )
                throw new Error(
                  "Revocation outcome is uncertain. Refresh grants before another operation.",
                );
              return result;
            }
            const result = await client.runScheduledStepDue(profileId, command);
            if (
              result.grant_id !== grantId ||
              result.submission_attempted !== false ||
              result.submission_confirmed !== false
            )
              throw new Error(
                "Scheduled step outcome is uncertain. Refresh reports; do not retry.",
              );
            return result;
          };
          return kind === "run-due"
            ? await withReviewedStep(grant.request.approval.run_id, operate)
            : await operate();
        } finally {
          pending.delete(grantId);
        }
      },
    );
}
