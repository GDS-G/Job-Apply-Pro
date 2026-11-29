import {
  BrowserWindow,
  dialog,
  ipcMain,
  type IpcMainInvokeEvent,
} from "electron";
import type {
  EmployerBindInput,
  EmployerOpenInput,
  EmployerRevokeInput,
  EmployerDestinationBinding,
  JobReadinessSnapshot,
} from "@job-apply-pro/contracts";
import type { BackendClient } from "./backend-client.js";
import { assertPlanningSender } from "./application-planning-ipc.js";
import { stepText } from "./full-application-step.js";

type Client = Pick<
  BackendClient,
  | "listWorkflows"
  | "getJobReadiness"
  | "listSupervisedPortalRuns"
  | "getEmployerHandoffState"
  | "previewEmployerHandoff"
  | "launchEmployerHandoff"
  | "previewEmployerBinding"
  | "approveEmployerBinding"
  | "revokeEmployerBinding"
>;
function object(args: unknown[], keys: string[]): Record<string, unknown> {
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
    throw new TypeError("Invalid employer review request.");
  return value as Record<string, unknown>;
}
function prose(value: unknown): string {
  if (
    typeof value !== "string" ||
    !value.trim() ||
    value !== value.trim() ||
    value.length > 200 ||
    /[\u0000-\u001f\u007f-\u009f]/.test(value)
  )
    throw new TypeError("Invalid employer identity.");
  return value;
}
function display(value: string): string {
  return value.replace(/[\u0000-\u001f\u007f-\u009f]/g, " ").slice(0, 500);
}
function scope(raw: Record<string, unknown>) {
  return {
    application_id: stepText(raw.application_id, "id"),
    profile_id: stepText(raw.profile_id, "id"),
  };
}
function sourceCapture(ready: JobReadinessSnapshot) {
  const source = ready.source;
  if (!source || !("capture" in source) || !source.capture)
    throw new Error("Saved board capture required.");
  return source.capture;
}
export function registerEmployerHandoffIpc(client: Client): void {
  const busy = new Set<string>();
  async function workflow(applicationId: string, profileId: string) {
    const matches = (await client.listWorkflows()).filter(
      (w) => w.application_id === applicationId && w.profile_id === profileId,
    );
    if (matches.length !== 1)
      throw new Error("Selected application or candidate changed.");
    return matches[0]!;
  }
  async function confirm(
    event: IpcMainInvokeEvent,
    title: string,
    message: string,
    detail: string,
    button: string,
  ) {
    assertPlanningSender(event);
    const result = await dialog.showMessageBox(
      BrowserWindow.fromWebContents(event.sender)!,
      {
        type: "question",
        title,
        message,
        detail,
        buttons: ["Cancel", button],
        defaultId: 0,
        cancelId: 0,
        noLink: true,
      },
    );
    if (result.response !== 1) return false;
    assertPlanningSender(event);
    return true;
  }
  async function locked<T>(
    event: IpcMainInvokeEvent,
    applicationId: string,
    action: () => Promise<T>,
  ): Promise<T> {
    assertPlanningSender(event);
    if (busy.has(applicationId))
      throw new Error("An employer review is already open.");
    busy.add(applicationId);
    try {
      return await action();
    } catch {
      throw new Error(
        "Employer review could not be confirmed. Refresh the saved employer state and current capture before retrying. No automatic retry was made.",
      );
    } finally {
      busy.delete(applicationId);
    }
  }
  ipcMain.handle("employer:state", async (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    const input = scope(object(args, ["application_id", "profile_id"]));
    await workflow(input.application_id, input.profile_id);
    const state = await client.getEmployerHandoffState(input.application_id);
    if (
      state.application_id !== input.application_id ||
      state.read_only !== true ||
      state.admissions.some(
        (a) =>
          a.context.application_id !== input.application_id ||
          a.context.profile_id !== input.profile_id,
      ) ||
      state.bindings.some(
        (b) =>
          b.context.application_id !== input.application_id ||
          b.context.profile_id !== input.profile_id,
      )
    )
      throw new Error("Employer state scope changed.");
    assertPlanningSender(event);
    return state;
  });
  ipcMain.handle(
    "employer:open-reviewed",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const raw = object(args, ["application_id", "profile_id", "control_key"]);
      const input: EmployerOpenInput = {
        ...scope(raw),
        control_key: stepText(raw.control_key, "key"),
      };
      return locked(event, input.application_id, async () => {
        const selected = await workflow(input.application_id, input.profile_id);
        const ready = await client.getJobReadiness(input.application_id);
        const capture = sourceCapture(ready);
        if (
          ready.profile_id !== input.profile_id ||
          ready.application_id !== input.application_id ||
          ready.workflow_id !== selected.workflow_id ||
          ready.status !== "READY" ||
          !ready.selection_review
        )
          throw new Error("Readiness changed.");
        const run = (await client.listSupervisedPortalRuns()).find(
          (r) => r.id === capture.run_id,
        );
        if (
          !run ||
          run.workflow_id !== capture.workflow_id ||
          run.browser_session_id !== capture.browser_session_id ||
          run.page_fingerprint !== capture.page_fingerprint ||
          run.state !== "AWAITING_USER"
        )
          throw new Error("Exact source capture changed.");
        const admission = await client.previewEmployerHandoff(
          input.application_id,
          {
            run_id: run.id,
            control_key: input.control_key,
            expected_page_fingerprint: run.page_fingerprint,
          },
        );
        const context = admission.context;
        if (
          context.application_id !== input.application_id ||
          context.profile_id !== input.profile_id ||
          context.workflow_id !== selected.workflow_id ||
          context.source_run_id !== run.id ||
          context.source_session_id !== run.browser_session_id ||
          context.source_workflow_id !== run.workflow_id ||
          context.document_version_id !==
            ready.selection_review.document_version_id ||
          admission.control_key !== input.control_key ||
          admission.source_page_fingerprint !== run.page_fingerprint ||
          admission.state !== "PREPARED" ||
          admission.target_session_id !== null ||
          !Number.isFinite(Date.parse(admission.expires_at)) ||
          Date.parse(admission.expires_at) <= Date.now() ||
          !!new URL(admission.target.display_url).search ||
          !!new URL(admission.target.display_url).hash ||
          !!new URL(admission.target.display_url).username ||
          !!new URL(admission.target.display_url).password ||
          !/^https:\/\/[^/?#]+$/.test(admission.target.origin) ||
          new URL(admission.target.display_url).origin !==
            admission.target.origin
        )
          throw new Error("Employer preview mismatched.");
        if (
          !(await confirm(
            event,
            "Open this employer destination?",
            `${display(selected.title)} at ${display(selected.employer)}`,
            `Candidate: ${display(selected.candidate_display_name)}\nSource: ${display(run.current_url)}\nDestination: ${display(admission.target.display_url)}\nExact allowed origin: ${display(admission.target.origin)}\nSelected document: ${display(context.document_version_id)}\n\nOpen this exact employer link in a separate browser profile. No credentials, document, answers or application will be submitted. Review the destination job before granting any form action.`,
            "Open reviewed destination",
          ))
        )
          return null;
        await workflow(input.application_id, input.profile_id);
        assertPlanningSender(event);
        const target = await client.launchEmployerHandoff(
          input.application_id,
          admission.id,
          {
            expected_review_fingerprint: admission.review_fingerprint,
            approved_target_origin: admission.target.origin,
            confirmation_phrase: "OPEN REVIEWED EMPLOYER DESTINATION",
          },
        );
        const saved = (
          await client.getEmployerHandoffState(input.application_id)
        ).admissions.find((a) => a.id === admission.id);
        if (
          !saved ||
          saved.state !== "LAUNCHED" ||
          saved.target_session_id !== target.browser_session_id ||
          target.workflow_id !== selected.workflow_id ||
          target.allowed_origins.length !== 1 ||
          target.allowed_origins[0] !== admission.target.origin ||
          target.state === "SUBMISSION_CONFIRMED"
        )
          throw new Error("Launch outcome requires review.");
        return { admission: saved, run: target };
      });
    },
  );
  ipcMain.handle(
    "employer:bind-reviewed",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const raw = object(args, [
        "application_id",
        "profile_id",
        "admission_id",
        "run_id",
        "expected_page_fingerprint",
        "evidence_kind",
        "employer",
        "title",
        "job_identifier",
      ]);
      if (
        !["STRUCTURED_POSTING", "EXPLICIT_REVIEW"].includes(
          String(raw.evidence_kind),
        )
      )
        throw new TypeError("Invalid identity evidence.");
      const input: EmployerBindInput = {
        ...scope(raw),
        admission_id: stepText(raw.admission_id, "uuid"),
        run_id: stepText(raw.run_id, "uuid"),
        expected_page_fingerprint: stepText(
          raw.expected_page_fingerprint,
          "page",
        ),
        evidence_kind: raw.evidence_kind as EmployerBindInput["evidence_kind"],
        employer: prose(raw.employer),
        title: prose(raw.title),
        job_identifier: prose(raw.job_identifier),
      };
      return locked(event, input.application_id, async () => {
        const selected = await workflow(input.application_id, input.profile_id);
        const { application_id, profile_id, admission_id, ...request } = input;
        const value = await client.previewEmployerBinding(
          application_id,
          admission_id,
          request,
        );
        if (
          value.context.application_id !== application_id ||
          value.context.profile_id !== profile_id ||
          value.context.workflow_id !== selected.workflow_id ||
          value.admission_id !== admission_id ||
          value.run_id !== input.run_id ||
          value.page_fingerprint !== input.expected_page_fingerprint ||
          value.status !== "PREPARED" ||
          value.identity.employer !== input.employer ||
          value.identity.title !== input.title ||
          value.identity.job_identifier !== input.job_identifier ||
          value.identity.evidence_kind !== input.evidence_kind
        )
          throw new Error("Binding scope changed.");
        if (
          !(await confirm(
            event,
            "Bind this exact employer job?",
            `${display(value.identity.title)} at ${display(value.identity.employer)}`,
            `Saved source job: ${display(selected.title)} at ${display(selected.employer)}\nCandidate: ${display(selected.candidate_display_name)}\nDestination origin: ${display(value.destination_origin)}\nDestination job identifier: ${display(value.identity.job_identifier)}\nIdentity evidence: ${value.identity.evidence_kind}\n\nConfirm that this is the same intended job. ${value.identity.evidence_kind === "EXPLICIT_REVIEW" ? "These identity details were entered manually; verify them against the browser page. " : ""}This binds the destination to this application and selected resume, but does not authorize filling, uploading, navigation or submission.`,
            "Bind reviewed employer job",
          ))
        )
          return null;
        await workflow(application_id, profile_id);
        assertPlanningSender(event);
        const result = await client.approveEmployerBinding(
          application_id,
          value.id,
          {
            expected_revision: value.revision,
            expected_review_fingerprint: value.review_fingerprint,
            confirmation_phrase: "BIND REVIEWED EMPLOYER JOB",
          },
        );
        requireBinding(result, value, "ACTIVE");
        return result;
      });
    },
  );
  ipcMain.handle(
    "employer:revoke-reviewed",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const raw = object(args, [
        "application_id",
        "profile_id",
        "binding_id",
        "expected_revision",
      ]);
      if (
        !Number.isSafeInteger(raw.expected_revision) ||
        Number(raw.expected_revision) < 1
      )
        throw new TypeError("Invalid binding revision.");
      const input: EmployerRevokeInput = {
        ...scope(raw),
        binding_id: stepText(raw.binding_id, "uuid"),
        expected_revision: Number(raw.expected_revision),
      };
      return locked(event, input.application_id, async () => {
        await workflow(input.application_id, input.profile_id);
        const value = (
          await client.getEmployerHandoffState(input.application_id)
        ).bindings.find((b) => b.id === input.binding_id);
        if (
          !value ||
          value.context.application_id !== input.application_id ||
          value.context.profile_id !== input.profile_id ||
          value.revision !== input.expected_revision ||
          value.status === "REVOKED"
        )
          throw new Error("Binding changed.");
        if (
          !(await confirm(
            event,
            "Revoke this employer binding?",
            `${display(value.identity.title)} at ${display(value.identity.employer)}`,
            `Destination: ${display(value.destination_origin)}\n\nStop new actions using this binding. An already-started browser action may finish; revoking does not undo earlier activity.`,
            "Revoke employer binding",
          ))
        )
          return null;
        assertPlanningSender(event);
        const result = await client.revokeEmployerBinding(
          input.application_id,
          value.id,
          {
            expected_revision: value.revision,
            confirmation_phrase: "REVOKE EMPLOYER JOB BINDING",
          },
        );
        requireBinding(result, value, "REVOKED");
        return result;
      });
    },
  );
}
function requireBinding(
  result: EmployerDestinationBinding,
  previous: EmployerDestinationBinding,
  status: "ACTIVE" | "REVOKED",
) {
  if (
    result.id !== previous.id ||
    result.revision !== previous.revision + 1 ||
    result.status !== status ||
    result.run_id !== previous.run_id ||
    result.browser_session_id !== previous.browser_session_id ||
    result.admission_id !== previous.admission_id ||
    result.review_fingerprint !== previous.review_fingerprint ||
    JSON.stringify(result.context) !== JSON.stringify(previous.context) ||
    JSON.stringify(result.identity) !== JSON.stringify(previous.identity)
  )
    throw new Error("Binding result needs review.");
}
