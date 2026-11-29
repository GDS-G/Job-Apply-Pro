import {
  BrowserWindow,
  dialog,
  ipcMain,
  type IpcMainInvokeEvent,
} from "electron";
import type {
  EmployerNativeStepInput,
  FullApplicationStepApproval,
} from "@job-apply-pro/contracts";
import type { BackendClient } from "./backend-client.js";
import { assertPlanningSender } from "./application-planning-ipc.js";
import {
  requireStepPlan,
  requireStepResult,
  stepText,
  validateStepApproval,
  withReviewedStep,
} from "./full-application-step.js";

type Client = Pick<
  BackendClient,
  | "listWorkflows"
  | "getJobReadiness"
  | "listSupervisedPortalRuns"
  | "getEmployerHandoffState"
  | "previewFullApplication"
  | "executeFullApplicationStep"
>;
const keys = [
  "request_id",
  "application_id",
  "profile_id",
  "run_id",
  "browser_session_id",
  "binding_id",
  "binding_revision",
  "control_key",
  "action",
  "review_page_fingerprint",
  "plan_review_fingerprint",
];
function input(args: unknown[]): EmployerNativeStepInput {
  const raw = args[0];
  if (
    args.length !== 1 ||
    !raw ||
    typeof raw !== "object" ||
    Array.isArray(raw) ||
    ![Object.prototype, null].includes(Object.getPrototypeOf(raw)) ||
    Reflect.ownKeys(raw).length !== keys.length ||
    Reflect.ownKeys(raw).some((k) => typeof k !== "string" || !keys.includes(k))
  )
    throw new TypeError("Invalid employer step selection.");
  const v = raw as Record<string, unknown>;
  for (const k of ["request_id", "run_id", "browser_session_id", "binding_id"])
    stepText(v[k], "uuid");
  for (const k of ["application_id", "profile_id"]) stepText(v[k], "id");
  stepText(v.control_key, "key");
  stepText(v.review_page_fingerprint, "page");
  stepText(v.plan_review_fingerprint, "hash");
  if (
    !Number.isSafeInteger(v.binding_revision) ||
    Number(v.binding_revision) < 1 ||
    !["REVIEW_DOCUMENT_UPLOAD", "REVIEW_NAVIGATION"].includes(String(v.action))
  )
    throw new TypeError("Invalid employer action.");
  return raw as EmployerNativeStepInput;
}
function display(value: string): string {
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
    .join("")
    .slice(0, 500);
}
export function registerEmployerNativeStepIpc(client: Client): void {
  const reviews = new Map<
    string,
    { sender: IpcMainInvokeEvent["sender"]; cancelled: boolean }
  >();
  ipcMain.handle(
    "employer:cancel-step-review",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      if (args.length !== 1)
        throw new TypeError("One request identity required.");
      const id = stepText(args[0], "uuid");
      const review = reviews.get(id);
      if (review?.sender === event.sender) review.cancelled = true;
    },
  );
  async function current(i: EmployerNativeStepInput) {
    const workflows = (await client.listWorkflows()).filter(
      (w) =>
        w.application_id === i.application_id && w.profile_id === i.profile_id,
    );
    if (workflows.length !== 1) throw new Error("Application changed.");
    const workflow = workflows[0]!;
    const state = await client.getEmployerHandoffState(i.application_id);
    const matches = state.bindings.filter((b) => b.id === i.binding_id);
    if (
      state.application_id !== i.application_id ||
      state.read_only !== true ||
      matches.length !== 1
    )
      throw new Error("Binding state changed.");
    const binding = matches[0]!;
    const c = binding.context;
    const admissions = state.admissions.filter(
      (a) => a.id === binding.admission_id,
    );
    if (
      binding.status !== "ACTIVE" ||
      binding.revision !== i.binding_revision ||
      binding.run_id !== i.run_id ||
      binding.browser_session_id !== i.browser_session_id ||
      c.application_id !== i.application_id ||
      c.profile_id !== i.profile_id ||
      c.workflow_id !== workflow.workflow_id ||
      admissions.length !== 1 ||
      admissions[0]!.state !== "LAUNCHED" ||
      admissions[0]!.target_session_id !== i.browser_session_id ||
      JSON.stringify(admissions[0]!.context) !== JSON.stringify(c)
    )
      throw new Error("Binding changed.");
    stepText(c.document_version_id, "id");
    stepText(c.document_sha256, "hash");
    const ready = await client.getJobReadiness(i.application_id);
    if (
      ready.status !== "READY" ||
      ready.application_id !== i.application_id ||
      ready.profile_id !== i.profile_id ||
      ready.workflow_id !== workflow.workflow_id ||
      ready.job_id !== c.job_id ||
      ready.source_fingerprint !== c.source_fingerprint ||
      ready.selection_review?.document_version_id !== c.document_version_id
    )
      throw new Error("Source or selected document changed.");
    const runs = (await client.listSupervisedPortalRuns()).filter(
      (r) => r.id === i.run_id,
    );
    const run = runs[0];
    if (
      runs.length !== 1 ||
      !run ||
      run.workflow_id !== workflow.workflow_id ||
      run.browser_session_id !== i.browser_session_id ||
      run.state !== "AWAITING_USER" ||
      run.page_fingerprint !== i.review_page_fingerprint ||
      run.allowed_origins.length !== 1 ||
      run.allowed_origins[0] !== binding.destination_origin ||
      new URL(run.current_url).origin !== binding.destination_origin
    )
      throw new Error("Capture changed.");
    const plan = await client.previewFullApplication(
      i.run_id,
      i.review_page_fingerprint,
    );
    requireStepPlan(plan, i.review_page_fingerprint, i.control_key, i.action);
    if (
      plan.review_fingerprint !== i.plan_review_fingerprint ||
      plan.origin !== binding.destination_origin ||
      plan.portal !== run.portal
    )
      throw new Error("Plan changed.");
    return { workflow, binding, ready, plan, run };
  }
  ipcMain.handle(
    "employer:execute-step-reviewed",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      const i = input(args);
      if (reviews.has(i.request_id)) throw new Error("Review already pending.");
      const review = { sender: event.sender, cancelled: false };
      reviews.set(i.request_id, review);
      const live = () => {
        assertPlanningSender(event);
        if (review.cancelled) throw new Error("Review cancelled.");
      };
      try {
        return await withReviewedStep(i.run_id, async () => {
          const before = await current(i);
          live();
          const b = before.binding,
            upload = i.action === "REVIEW_DOCUMENT_UPLOAD";
          const result = await dialog.showMessageBox(
            BrowserWindow.fromWebContents(event.sender)!,
            {
              type: "question",
              title: upload
                ? "Attach this selected document?"
                : "Advance this employer form?",
              message: `${display(b.identity.title)} at ${display(b.identity.employer)}`,
              detail: `Candidate: ${display(before.workflow.candidate_display_name)}\nDestination: ${display(b.destination_origin)}\nJob identifier: ${display(b.identity.job_identifier)}\nControl: ${display(before.plan.controls.find((c) => c.control_key === i.control_key)!.label)}\nBinding: ${b.id}, revision ${b.revision}\n${upload ? `Selected immutable document version: ${b.context.document_version_id}\nSHA-256: ${b.context.document_sha256}\n\nThis attaches the selected document to the employer page. Exact attachment verification does not prove employer acceptance.` : "This performs only this exact Next or Continue action. A changed job, account or unproven continuation stops further steps."}\n\nNo final submission is authorized. Capture the page again after this one operation.`,
              buttons: [
                "Cancel",
                upload ? "Attach selected document" : "Advance exact form step",
              ],
              defaultId: 0,
              cancelId: 0,
              noLink: true,
            },
          );
          if (result.response !== 1 || review.cancelled) return null;
          live();
          const after = await current(i);
          live();
          if (JSON.stringify(before) !== JSON.stringify(after))
            throw new Error("Reviewed facts changed.");
          const command: FullApplicationStepApproval = {
            application_id: i.application_id,
            run_id: i.run_id,
            control_key: i.control_key,
            action: i.action,
            review_page_fingerprint: i.review_page_fingerprint,
            plan_review_fingerprint: i.plan_review_fingerprint,
            employer_approval: {
              binding_id: b.id,
              expected_binding_revision: b.revision,
              ...(upload
                ? {
                    document_version_id: b.context.document_version_id,
                    document_sha256: b.context.document_sha256,
                  }
                : {}),
              confirmation_phrase: "EXECUTE REVIEWED EMPLOYER STEP",
            },
          };
          validateStepApproval(command);
          live();
          const executed = await client.executeFullApplicationStep(command);
          requireStepResult(executed, command);
          if (
            executed.native_execution?.browser_session_id !==
            i.browser_session_id
          )
            throw new Error("Effect session changed.");
          const next = executed.continuation_binding;
          if (
            next &&
            (upload ||
              next.id !== b.id ||
              next.status !== "ACTIVE" ||
              next.revision !== b.revision + 1 ||
              next.admission_id !== b.admission_id ||
              next.run_id !== b.run_id ||
              next.browser_session_id !== b.browser_session_id ||
              next.destination_origin !== b.destination_origin ||
              next.destination_target_fingerprint !==
                b.destination_target_fingerprint ||
              next.account_context_fingerprint !==
                b.account_context_fingerprint ||
              next.browser_context_id !== b.browser_context_id ||
              next.review_fingerprint !== b.review_fingerprint ||
              next.created_at !== b.created_at ||
              next.observation_sequence <= b.observation_sequence ||
              !/^[a-f0-9]{64}$/.test(next.destination_url_fingerprint) ||
              next.continuation?.from_url_fingerprint !==
                b.destination_url_fingerprint ||
              !/^[a-f0-9]{64}$/.test(next.continuation.action_fingerprint) ||
              JSON.stringify(next.context) !== JSON.stringify(b.context) ||
              JSON.stringify(next.identity) !== JSON.stringify(b.identity) ||
              next.continuation?.prior_revision !== b.revision ||
              next.continuation.browser_action_id !==
                executed.native_execution.browser_action_id ||
              next.continuation.from_page_fingerprint !==
                i.review_page_fingerprint ||
              next.page_fingerprint !==
                executed.native_execution.after_fingerprint)
          )
            throw new Error("Continuation needs review.");
          return executed;
        });
      } catch {
        throw new Error(
          "Employer step could not be verified. Capture the page and refresh employer state; do not repeat the operation. No automatic retry was made.",
        );
      } finally {
        reviews.delete(i.request_id);
      }
    },
  );
}
