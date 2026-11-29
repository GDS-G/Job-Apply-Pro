import type {
  FullApplicationAssessment,
  FullApplicationStepApproval,
  FullApplicationStepResult,
} from "@job-apply-pro/contracts";

const id = /^[A-Za-z0-9_-]{1,100}$/;
const uuid =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const key = /^[A-Za-z0-9_.:-]{1,200}$/;
const page = /^[a-f0-9]{32}$/;
const hash = /^[a-f0-9]{64}$/;
export function stepText(
  value: unknown,
  kind: "id" | "uuid" | "key" | "page" | "hash",
): string {
  if (
    typeof value !== "string" ||
    value !== value.trim() ||
    !{ id, uuid, key, page, hash }[kind].test(value)
  )
    throw new TypeError("Invalid reviewed application step.");
  return value;
}
function exact(
  value: unknown,
  required: string[],
  optional: string[] = [],
): Record<string, unknown> {
  if (
    !value ||
    typeof value !== "object" ||
    Array.isArray(value) ||
    ![Object.prototype, null].includes(Object.getPrototypeOf(value))
  )
    throw new TypeError("Invalid reviewed application step.");
  const keys = Reflect.ownKeys(value);
  if (
    required.some((k) => !keys.includes(k)) ||
    keys.some(
      (k) => typeof k !== "string" || ![...required, ...optional].includes(k),
    )
  )
    throw new TypeError("Invalid reviewed application step.");
  return value as Record<string, unknown>;
}
export function validateStepApproval(
  value: unknown,
): asserts value is FullApplicationStepApproval {
  const input = exact(
    value,
    [
      "application_id",
      "run_id",
      "control_key",
      "action",
      "review_page_fingerprint",
      "plan_review_fingerprint",
    ],
    ["field_approval", "greenhouse_approval", "employer_approval"],
  );
  stepText(input.application_id, "id");
  stepText(input.run_id, "uuid");
  stepText(input.control_key, "key");
  stepText(input.review_page_fingerprint, "page");
  stepText(input.plan_review_fingerprint, "hash");
  if (input.action === "REVIEW_FIELD") {
    if (input.greenhouse_approval != null || input.employer_approval != null)
      throw new TypeError("Mixed step approvals are forbidden.");
    const field = exact(
      input.field_approval,
      ["binding_id", "review_page_fingerprint", "confirmation_phrase"],
      ["greenhouse_form_review_fingerprint"],
    );
    stepText(field.binding_id, "id");
    if (
      field.review_page_fingerprint !== input.review_page_fingerprint ||
      field.confirmation_phrase !== "EXECUTE APPROVED FIELD"
    )
      throw new TypeError("Field approval does not match.");
    if (field.greenhouse_form_review_fingerprint != null)
      stepText(field.greenhouse_form_review_fingerprint, "hash");
  } else if (
    input.action === "REVIEW_DOCUMENT_UPLOAD" ||
    input.action === "REVIEW_NAVIGATION"
  ) {
    if (input.field_approval != null)
      throw new TypeError("Mixed step approvals are forbidden.");
    if (input.employer_approval != null) {
      if (input.greenhouse_approval != null)
        throw new TypeError("Mixed step approvals are forbidden.");
      const employer = exact(
        input.employer_approval,
        ["binding_id", "expected_binding_revision", "confirmation_phrase"],
        ["document_version_id", "document_sha256"],
      );
      stepText(employer.binding_id, "uuid");
      if (
        !Number.isSafeInteger(employer.expected_binding_revision) ||
        Number(employer.expected_binding_revision) < 1 ||
        employer.confirmation_phrase !== "EXECUTE REVIEWED EMPLOYER STEP"
      )
        throw new TypeError("Employer approval does not match.");
      if (input.action === "REVIEW_DOCUMENT_UPLOAD") {
        stepText(employer.document_version_id, "id");
        stepText(employer.document_sha256, "hash");
      } else if (
        employer.document_version_id != null ||
        employer.document_sha256 != null
      )
        throw new TypeError("Navigation cannot approve a document.");
      return;
    }
    const gh = exact(input.greenhouse_approval, [
      "application_id",
      "run_id",
      "control_key",
      "action",
      "form_review_fingerprint",
      "preview_fingerprint",
      "confirmation_phrase",
    ]);
    if (
      ["application_id", "run_id", "control_key", "action"].some(
        (k) => input[k] !== gh[k],
      ) ||
      gh.confirmation_phrase !==
        (input.action === "REVIEW_DOCUMENT_UPLOAD"
          ? "UPLOAD REVIEWED GREENHOUSE DOCUMENT"
          : "ADVANCE REVIEWED GREENHOUSE FORM")
    )
      throw new TypeError("Greenhouse approval does not match.");
    stepText(gh.form_review_fingerprint, "hash");
    stepText(gh.preview_fingerprint, "hash");
  } else throw new TypeError("Unsupported full application action.");
}
export function requireStepPlan(
  plan: FullApplicationAssessment,
  fingerprint: string,
  controlKey: string,
  action: FullApplicationStepApproval["action"],
): void {
  const controls = plan.controls.filter((c) => c.control_key === controlKey);
  if (
    !plan.supported ||
    plan.execution_authorized !== false ||
    plan.page_fingerprint !== fingerprint ||
    controls.length !== 1 ||
    controls[0]?.action !== action ||
    (action === "REVIEW_NAVIGATION" && !plan.ready_to_advance)
  )
    throw new Error(
      "The full application plan changed or this step is unavailable. Capture and review again.",
    );
  stepText(plan.review_fingerprint, "hash");
}
export function requireStepResult(
  result: FullApplicationStepResult,
  input: FullApplicationStepApproval,
): void {
  if (
    result.application_id !== input.application_id ||
    result.run_id !== input.run_id ||
    result.control_key !== input.control_key ||
    result.action !== input.action ||
    result.capture_required !== true
  )
    throw new Error(
      "The application step result could not be verified. Capture current evidence; do not retry.",
    );
  if (result.operation_verified !== true)
    throw new Error(
      "This operation is not verified. Refresh current evidence and capture the page; do not retry the operation.",
    );
  if (input.action === "REVIEW_FIELD") {
    const field = result.field_execution;
    if (
      result.native_execution != null ||
      result.continuation_binding != null ||
      result.run != null ||
      !field ||
      field.verified !== true ||
      Boolean(field.error) ||
      field.application_id !== input.application_id ||
      field.supervised_run_id !== input.run_id ||
      field.control_key !== input.control_key ||
      field.binding_id !== input.field_approval?.binding_id ||
      field.page_fingerprint_before !== input.review_page_fingerprint
    )
      throw new Error("The field outcome could not be verified. Do not retry.");
  } else if (input.employer_approval != null) {
    const effect = exact(result.native_execution, [
      "browser_action_id",
      "browser_session_id",
      "action_kind",
      "verification_kind",
      "control_key",
      "before_fingerprint",
      "after_fingerprint",
      "verified",
      "error",
    ]);
    stepText(effect.browser_action_id, "uuid");
    stepText(effect.browser_session_id, "uuid");
    stepText(effect.after_fingerprint, "page");
    const upload = input.action === "REVIEW_DOCUMENT_UPLOAD";
    if (
      result.field_execution != null ||
      result.run != null ||
      effect.control_key !== input.control_key ||
      effect.before_fingerprint !== input.review_page_fingerprint ||
      effect.verified !== true ||
      effect.error !== null ||
      effect.action_kind !== (upload ? "UPLOAD" : "CLICK") ||
      effect.verification_kind !==
        (upload ? "FILE_INPUT_SHA256" : "APPLICATION_STAGE_ADVANCED") ||
      typeof result.binding_review_required !== "boolean" ||
      (upload && result.continuation_binding != null) ||
      (!upload &&
        !result.binding_review_required &&
        !result.continuation_binding)
    )
      throw new Error("The employer operation needs review. Do not retry.");
  } else if (
    result.native_execution != null ||
    result.continuation_binding != null ||
    result.field_execution != null ||
    result.run?.id !== input.run_id ||
    result.run.portal !== "GREENHOUSE"
  )
    throw new Error("The form outcome could not be verified. Do not retry.");
}

const pendingRuns = new Set<string>();
export async function withReviewedStep<T>(
  runId: string,
  operation: () => Promise<T>,
): Promise<T> {
  if (pendingRuns.has(runId))
    throw new Error(
      "An application step is already being reviewed. Do not repeat it.",
    );
  pendingRuns.add(runId);
  try {
    return await operation();
  } finally {
    pendingRuns.delete(runId);
  }
}
