import { useEffect, useRef, useState } from "react";
import type {
  EmployerDestinationBinding,
  FullApplicationAssessment,
  FullApplicationControl,
  SupervisedPortalRunSnapshot,
  WorkflowRunSnapshot,
} from "@job-apply-pro/contracts";
export function EmployerNativeStepControls({
  plan,
  run,
  workflow,
  disabled,
}: {
  plan: FullApplicationAssessment;
  run: SupervisedPortalRunSnapshot;
  workflow: WorkflowRunSnapshot;
  disabled: boolean;
}) {
  const scope = JSON.stringify([
    workflow.application_id,
    workflow.profile_id,
    workflow.workflow_id,
    run.id,
    run.browser_session_id,
    run.page_fingerprint,
    run.state,
    plan.review_fingerprint,
    disabled,
  ]);
  const generation = useRef({ scope, id: 0 });
  if (generation.current.scope !== scope)
    generation.current = { scope, id: generation.current.id + 1 };
  const mounted = useRef(true),
    request = useRef<string | null>(null),
    lock = useRef(false);
  const [bindings, setBindings] = useState<EmployerDestinationBinding[]>([]);
  const [selected, setSelected] = useState("");
  const [pending, setPending] = useState(false),
    [hold, setHold] = useState(false),
    [notice, setNotice] = useState("");
  const available =
    !disabled &&
    run.state === "AWAITING_USER" &&
    run.workflow_id === workflow.workflow_id &&
    plan.supported &&
    plan.execution_authorized === false &&
    plan.page_fingerprint === run.page_fingerprint;
  function cancel() {
    if (request.current)
      void window.jobApplyPro.workbench
        .cancelEmployerStepReview(request.current)
        .catch(() => {});
  }
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      cancel();
    };
  }, []);
  useEffect(() => {
    cancel();
    request.current = null;
    lock.current = false;
    setPending(false);
    setHold(false);
    setNotice("");
    setBindings([]);
    setSelected("");
    const id = generation.current.id;
    if (!available) return;
    void window.jobApplyPro.workbench
      .getEmployerHandoffState(workflow.application_id, workflow.profile_id)
      .then((state) => {
        if (!mounted.current || id !== generation.current.id) return;
        if (
          state.application_id !== workflow.application_id ||
          state.read_only !== true
        )
          throw new Error("State changed");
        const current = state.bindings.filter(
          (b) =>
            b.status === "ACTIVE" &&
            b.context.application_id === workflow.application_id &&
            b.context.profile_id === workflow.profile_id &&
            b.context.workflow_id === workflow.workflow_id &&
            b.run_id === run.id &&
            b.browser_session_id === run.browser_session_id &&
            b.destination_origin === plan.origin,
        );
        setBindings(current);
        if (current.length === 1) setSelected(current[0]!.id);
      })
      .catch(() => {
        if (mounted.current && id === generation.current.id)
          setNotice(
            "Employer state unavailable. Refresh the employer binding and capture again.",
          );
      });
  }, [scope]);
  const binding = bindings.find((b) => b.id === selected);
  const controls = plan.controls.filter(
    (c) =>
      c.action === "REVIEW_DOCUMENT_UPLOAD" || c.action === "REVIEW_NAVIGATION",
  );
  async function execute(control: FullApplicationControl) {
    if (
      !available ||
      !binding ||
      lock.current ||
      hold ||
      !["REVIEW_DOCUMENT_UPLOAD", "REVIEW_NAVIGATION"].includes(
        control.action,
      ) ||
      (control.action === "REVIEW_NAVIGATION" && !plan.ready_to_advance)
    )
      return;
    const id = generation.current.id;
    const requestId = crypto.randomUUID();
    request.current = requestId;
    lock.current = true;
    setPending(true);
    setNotice("");
    const fresh = () => mounted.current && generation.current.id === id;
    try {
      const result =
        await window.jobApplyPro.workbench.reviewAndExecuteEmployerStep({
          request_id: requestId,
          application_id: workflow.application_id,
          profile_id: workflow.profile_id,
          run_id: run.id,
          browser_session_id: run.browser_session_id,
          binding_id: binding.id,
          binding_revision: binding.revision,
          control_key: control.control_key,
          action: control.action as
            "REVIEW_DOCUMENT_UPLOAD" | "REVIEW_NAVIGATION",
          review_page_fingerprint: run.page_fingerprint,
          plan_review_fingerprint: plan.review_fingerprint,
        });
      if (!fresh()) return;
      if (!result) {
        setNotice("Review cancelled. No operation was authorized.");
        return;
      }
      setHold(true);
      const effect = result.native_execution;
      if (
        result.application_id !== workflow.application_id ||
        result.run_id !== run.id ||
        result.control_key !== control.control_key ||
        result.action !== control.action ||
        !result.operation_verified ||
        result.capture_required !== true ||
        !effect ||
        effect.browser_session_id !== run.browser_session_id ||
        effect.before_fingerprint !== run.page_fingerprint ||
        !effect.verified ||
        effect.error !== null
      )
        throw new Error("Unverified outcome");
      setNotice(
        `${control.action === "REVIEW_DOCUMENT_UPLOAD" ? "Exact document attachment verified. Employer acceptance is not confirmed." : "Exact form navigation verified."} Capture the current page before another operation.${result.binding_review_required ? " Review the employer job binding again before continuing." : ""}`,
      );
    } catch {
      if (fresh()) {
        setHold(true);
        setNotice(
          "Operation outcome needs review. Capture the page and refresh employer state; do not repeat the operation.",
        );
      }
    } finally {
      if (fresh()) {
        lock.current = false;
        request.current = null;
        setPending(false);
      }
    }
  }
  if (!controls.length) return null;
  return (
    <section aria-label="Reviewed employer form steps">
      <strong>Employer form steps</strong>
      <p>
        One exact upload or Next step requires native approval against the
        active employer binding. Final submission is unavailable here.
      </p>
      {bindings.length ? (
        <label>
          Active employer binding
          <select
            aria-label="Active employer binding"
            value={selected}
            disabled={pending || hold || !available}
            onChange={(event) => setSelected(event.target.value)}
          >
            <option value="">Choose a binding</option>
            {bindings.map((b) => (
              <option key={b.id} value={b.id}>
                {b.identity.title} at {b.identity.employer}, revision{" "}
                {b.revision}
              </option>
            ))}
          </select>
        </label>
      ) : (
        <p>Bind the current employer job before executing a form step.</p>
      )}
      {binding ? (
        <p>
          {binding.destination_origin} · Job {binding.identity.job_identifier} ·
          Selected document version {binding.context.document_version_id}
        </p>
      ) : null}
      {controls.map((control) => (
        <button
          key={control.control_key}
          type="button"
          disabled={
            !available ||
            !binding ||
            pending ||
            hold ||
            (control.action === "REVIEW_NAVIGATION" && !plan.ready_to_advance)
          }
          onClick={() => void execute(control)}
        >
          Review{" "}
          {control.action === "REVIEW_DOCUMENT_UPLOAD"
            ? "document attachment"
            : "Next step"}
          : {control.label}
        </button>
      ))}
      {pending ? (
        <>
          <p role="status">Native review or operation pending.</p>
          <button
            type="button"
            onClick={() => {
              cancel();
              setNotice(
                "Cancellation requested. An already-started operation may finish; do not retry.",
              );
            }}
          >
            Cancel pending review
          </button>
        </>
      ) : null}
      {notice ? <p role="status">{notice}</p> : null}
    </section>
  );
}
