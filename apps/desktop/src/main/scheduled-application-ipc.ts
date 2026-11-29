import {
  BrowserWindow,
  dialog,
  ipcMain,
  type IpcMainInvokeEvent,
} from "electron";
import type {
  ScheduledApplicationApproval,
  ScheduledApplicationGrant,
  ScheduledApplicationPreviewRequest,
  ScheduledApplicationReview,
  ScheduledApplicationScope,
} from "@job-apply-pro/contracts";
import { assertPlanningSender } from "./application-planning-ipc.js";
import { stepText } from "./full-application-step.js";

export interface ScheduledApplicationClient {
  listScheduledApplications(
    profileId: string,
    applicationId: string,
  ): Promise<ScheduledApplicationGrant[]>;
  previewScheduledApplication(
    profileId: string,
    applicationId: string,
    command: ScheduledApplicationPreviewRequest,
  ): Promise<ScheduledApplicationReview>;
  approveScheduledApplication(
    profileId: string,
    applicationId: string,
    command: ScheduledApplicationApproval,
  ): Promise<ScheduledApplicationGrant>;
  revokeScheduledApplication(
    profileId: string,
    applicationId: string,
    grantId: string,
    command: { expected_revision: number },
  ): Promise<ScheduledApplicationGrant>;
}
function object(args: unknown[], keys: string[]): Record<string, unknown> {
  if (
    args.length !== 1 ||
    !args[0] ||
    typeof args[0] !== "object" ||
    Array.isArray(args[0]) ||
    ![Object.prototype, null].includes(Object.getPrototypeOf(args[0])) ||
    Reflect.ownKeys(args[0]).length !== keys.length ||
    Reflect.ownKeys(args[0]).some(
      (key) => typeof key !== "string" || !keys.includes(key),
    )
  )
    throw new TypeError("One exact scheduled application request is required.");
  return args[0] as Record<string, unknown>;
}
function scope(raw: Record<string, unknown>): ScheduledApplicationScope {
  return {
    profile_id: stepText(raw.profile_id, "uuid"),
    application_id: stepText(raw.application_id, "id"),
  };
}
function positive(value: unknown): number {
  if (!Number.isSafeInteger(value) || Number(value) < 1)
    throw new TypeError("Invalid revision.");
  return Number(value);
}
function clean(value: string): string {
  return [...value]
    .map((character) => {
      const code = character.charCodeAt(0);
      return code < 32 ||
        (code >= 127 && code <= 159) ||
        (code >= 0x202a && code <= 0x202e) ||
        (code >= 0x2066 && code <= 0x2069)
        ? " "
        : character;
    })
    .join("");
}

function same(a: unknown, b: unknown): boolean {
  const canonical = (value: unknown): string => {
    if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
    if (value && typeof value === "object")
      return `{${Object.keys(value)
        .sort()
        .map(
          (key) =>
            `${JSON.stringify(key)}:${canonical((value as Record<string, unknown>)[key])}`,
        )
        .join(",")}}`;
    return JSON.stringify(value);
  };
  return canonical(a) === canonical(b);
}
function validateReview(
  result: ScheduledApplicationReview,
  selected: ScheduledApplicationScope,
  request: ScheduledApplicationPreviewRequest,
): void {
  const p = result.preview,
    a = p.authorization,
    c = a.context;
  if (
    !/^[a-f0-9]{64}$/.test(result.review_fingerprint) ||
    !/^[a-f0-9]{64}$/.test(p.steps_fingerprint) ||
    p.profile_id !== selected.profile_id ||
    p.application_id !== selected.application_id ||
    c.profile_id !== selected.profile_id ||
    c.application_id !== selected.application_id ||
    a.id !== request.authorization_id ||
    a.revision !== request.expected_authorization_revision ||
    a.status !== "ACTIVE" ||
    p.schedule.policy.id !== request.schedule_id ||
    p.schedule.policy.profile_id !== selected.profile_id ||
    !p.schedule.policy.enabled ||
    p.budget.profile_id !== selected.profile_id ||
    p.budget.max_dispatches_per_utc_day < 1 ||
    p.budget.max_dispatches_per_utc_day > 100 ||
    p.occurrence.profile_id !== selected.profile_id ||
    p.occurrence.schedule_id !== request.schedule_id ||
    p.requires_open_app !== true ||
    p.starts_once !== true ||
    p.final_submission_supported !== false ||
    a.request.final_submission !== "SEPARATE_REVIEW_REQUIRED" ||
    !Number.isFinite(Date.parse(a.request.expires_at)) ||
    Date.parse(a.request.expires_at) <= Date.now() ||
    !Number.isFinite(Date.parse(p.occurrence.scheduled_at)) ||
    Date.parse(p.occurrence.scheduled_at) >= Date.parse(a.request.expires_at) ||
    !Number.isInteger(a.request.max_steps) ||
    a.request.max_steps < 1 ||
    a.request.max_steps > 100 ||
    !Number.isInteger(a.request.max_navigation_steps) ||
    a.request.max_navigation_steps < 0 ||
    a.request.max_navigation_steps > 20 ||
    !Number.isInteger(a.request.max_run_seconds) ||
    a.request.max_run_seconds < 1 ||
    a.request.max_run_seconds > 3600 ||
    !Array.isArray(c.answers) ||
    c.answers.length < 1 ||
    c.answers.length > 100
  )
    throw new Error(
      "Scheduled application review has changed or is unavailable.",
    );
}

export function registerScheduledApplicationIpc(
  client: ScheduledApplicationClient,
): void {
  const pending = new Map<string, { reviewId: string; cancelled: boolean }>();
  const scopeKeys = ["profile_id", "application_id"];
  const reviewKeys = [...scopeKeys, "review_id"];
  const keyFor = (
    event: IpcMainInvokeEvent,
    selected: ScheduledApplicationScope,
  ) => `${event.sender.id}:${selected.profile_id}:${selected.application_id}`;
  ipcMain.handle(
    "scheduled-applications:list",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const selected = scope(object(args, scopeKeys));
      const grants = await client.listScheduledApplications(
        selected.profile_id,
        selected.application_id,
      );
      if (
        grants.some(
          (g) =>
            g.preview.profile_id !== selected.profile_id ||
            g.preview.application_id !== selected.application_id ||
            (g.report != null && g.report.submitted !== false),
        )
      )
        throw new Error("Scheduled grant scope changed.");
      return grants;
    },
  );
  ipcMain.handle(
    "scheduled-applications:cancel-review",
    (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const raw = object(args, reviewKeys),
        selected = scope(raw);
      const current = pending.get(keyFor(event, selected));
      if (current?.reviewId === stepText(raw.review_id, "uuid"))
        current.cancelled = true;
    },
  );
  for (const kind of ["approve", "revoke"] as const) {
    ipcMain.handle(
      `scheduled-applications:${kind}`,
      async (event, ...args: unknown[]) => {
        assertPlanningSender(event);
        const raw = object(args, [
          ...reviewKeys,
          ...(kind === "approve"
            ? [
                "schedule_id",
                "authorization_id",
                "expected_authorization_revision",
              ]
            : ["grant_id", "expected_revision"]),
        ]);
        const selected = scope(raw),
          key = keyFor(event, selected),
          frame = event.senderFrame;
        const reviewId = stepText(raw.review_id, "uuid");
        if (pending.has(key))
          throw new Error("A scheduled application review is already open.");
        const review = { reviewId, cancelled: false };
        pending.set(key, review);
        const check = () => {
          assertPlanningSender(event);
          if (
            review.cancelled ||
            pending.get(key) !== review ||
            frame !== event.sender.mainFrame
          )
            throw new Error("Scheduled application review was cancelled.");
        };
        try {
          if (kind === "approve") {
            const request: ScheduledApplicationPreviewRequest = {
              schedule_id: stepText(raw.schedule_id, "uuid"),
              authorization_id: stepText(raw.authorization_id, "id"),
              expected_authorization_revision: positive(
                raw.expected_authorization_revision,
              ),
            };
            const first = await client.previewScheduledApplication(
              selected.profile_id,
              selected.application_id,
              request,
            );
            check();
            validateReview(first, selected, request);
            const p = first.preview,
              a = p.authorization,
              c = a.context;
            const choice = await dialog.showMessageBox(
              BrowserWindow.fromWebContents(event.sender)!,
              {
                type: "warning",
                title: "Schedule this approved application once?",
                message: `Run the existing approved application at ${clean(p.occurrence.scheduled_at)}.`,
                detail: `Candidate: ${clean(selected.profile_id)}\nApplication: ${clean(selected.application_id)}\nJob: ${clean(c.job_id)}\nProvider: ${clean(c.portal)}\nOrigin: ${clean(c.origin)}\nBrowser profile/session: ${clean(c.profile_name)} / ${clean(c.browser_session_id)}\nAccount fingerprint: ${clean(c.account_context_fingerprint)}\nResume: ${clean(c.document_version_id ?? "none")} / ${clean(c.document_sha256 ?? "none")}\nReviewed answer fields: ${c.answers.map((answer) => clean(answer.canonical_field)).join(", ")}\nSchedule: ${clean(p.schedule.policy.time_zone)}, revision ${p.schedule.revision}\nDaily job cap: ${p.budget.max_dispatches_per_utc_day}, revision ${p.budget.revision}\nExisting authority limits: ${a.request.max_steps} total steps, ${a.request.max_navigation_steps} navigation steps, ${a.request.max_run_seconds} seconds.\nAuthority expires: ${clean(a.request.expires_at)}\n\nThis distinct permission starts one bounded continuation automatically when due while this app remains open, possibly immediately. It does not run searches or approve new jobs. Existing candidate, account, answer, resume and destination checks remain. Unknown questions, login, challenges, legal controls, final review and uncertain effects stop the run. No final submission or automatic retry. Restart requires a new schedule review. Revoke stops later steps but cannot undo an in-flight effect.`,
                buttons: ["Cancel", "Schedule this application once"],
                defaultId: 0,
                cancelId: 0,
                noLink: true,
              },
            );
            if (choice.response !== 1) return null;
            check();
            const second = await client.previewScheduledApplication(
              selected.profile_id,
              selected.application_id,
              request,
            );
            check();
            validateReview(second, selected, request);
            if (!same(first, second))
              throw new Error("Scheduled review changed during confirmation.");
            const grant = await client.approveScheduledApplication(
              selected.profile_id,
              selected.application_id,
              {
                ...request,
                expected_review_fingerprint: first.review_fingerprint,
                confirmation_phrase: "AUTHORIZE THIS SCHEDULED APPLICATION",
              },
            );
            if (
              !same(grant.preview, first.preview) ||
              grant.state !== "PENDING" ||
              grant.revision !== 1 ||
              grant.report !== null ||
              grant.admission_id !== null
            )
              throw new Error(
                "Scheduled grant outcome is uncertain. Refresh; do not repeat approval.",
              );
            return grant;
          }
          const grantId = stepText(raw.grant_id, "uuid"),
            revision = positive(raw.expected_revision);
          const grants = await client.listScheduledApplications(
            selected.profile_id,
            selected.application_id,
          );
          check();
          const grant = grants.find(
            (g) =>
              g.id === grantId &&
              g.revision === revision &&
              ["PENDING", "ADMITTED"].includes(g.state) &&
              g.preview.profile_id === selected.profile_id &&
              g.preview.application_id === selected.application_id,
          );
          if (!grant)
            throw new Error(
              "Scheduled grant changed; refresh before revoking.",
            );
          const choice = await dialog.showMessageBox(
            BrowserWindow.fromWebContents(event.sender)!,
            {
              type: "warning",
              title: "Revoke this scheduled application?",
              message: "Stop future steps under this schedule grant.",
              detail: `Application: ${clean(selected.application_id)}\nGrant: ${grantId}\nThis cannot undo an in-flight effect. It does not delete history or revoke the separate original application authority.`,
              buttons: ["Cancel", "Revoke scheduled grant"],
              defaultId: 0,
              cancelId: 0,
              noLink: true,
            },
          );
          if (choice.response !== 1) return null;
          check();
          const result = await client.revokeScheduledApplication(
            selected.profile_id,
            selected.application_id,
            grantId,
            { expected_revision: revision },
          );
          if (
            result.id !== grantId ||
            result.state !== "REVOKED" ||
            result.revision <= revision ||
            result.preview.profile_id !== selected.profile_id ||
            result.preview.application_id !== selected.application_id
          )
            throw new Error(
              "Revocation outcome is uncertain. Refresh the scheduled grant.",
            );
          return result;
        } finally {
          if (pending.get(key) === review) pending.delete(key);
        }
      },
    );
  }
}
