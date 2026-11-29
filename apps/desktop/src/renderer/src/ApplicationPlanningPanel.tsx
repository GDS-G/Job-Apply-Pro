import { EmployerNativeStepControls } from "./EmployerNativeStepControls";
import { useEffect, useRef, useState } from "react";
import type {
  ApplicationRoute,
  SupervisedBoardAssessment,
  FullApplicationAssessment,
  SupervisedPortalRunSnapshot,
  WorkflowRunSnapshot,
} from "@job-apply-pro/contracts";

import { BoardSavePanel } from "./BoardSavePanel";

export function ApplicationPlanningPanel({
  run,
  workflow,
  disabled,
  onImported,
}: {
  run: SupervisedPortalRunSnapshot;
  workflow: WorkflowRunSnapshot;
  disabled: boolean;
  onImported?: (workflow: WorkflowRunSnapshot) => void;
}) {
  const scope = JSON.stringify([
    workflow.profile_id,
    workflow.workflow_id,
    run.id,
    run.browser_session_id,
    run.page_fingerprint,
    run.current_url,
    run.state,
    disabled,
  ]);
  const revision = useRef({ scope, id: 0 });
  if (revision.current.scope !== scope)
    revision.current = { scope, id: revision.current.id + 1 };
  const mounted = useRef(true);
  const lock = useRef<number | null>(null);
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<{
    scope: string;
    plan?: FullApplicationAssessment;
    route?: ApplicationRoute;
    board?: SupervisedBoardAssessment;
    error?: string;
  } | null>(null);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    lock.current = null;
    setPending(false);
    setResult(null);
  }, [scope]);
  const available =
    !disabled &&
    run.workflow_id === workflow.workflow_id &&
    !["STOPPED", "SUBMISSION_CONFIRMED"].includes(run.state);
  const current = result?.scope === scope ? result : null;
  async function preview(controlKey?: string, boardReview = false) {
    const id = revision.current.id;
    if (!available || lock.current === id) return;
    lock.current = id;
    setPending(true);
    setResult(null);
    const fresh = () => mounted.current && revision.current.id === id;
    try {
      if (boardReview) {
        const board = await window.jobApplyPro.workbench.reviewBoardAssessment(
          run.id,
        );
        if (!fresh()) return;
        const assessment = board.assessment;
        if (
          board.run_id !== run.id ||
          board.browser_session_id !== run.browser_session_id ||
          board.read_only !== true ||
          assessment.page_fingerprint !== run.page_fingerprint ||
          assessment.source_url !== run.current_url ||
          assessment.source_origin !== new URL(run.current_url).origin ||
          assessment.portal !== run.portal ||
          assessment.production_validated !== false ||
          (assessment.form && assessment.form.submission_authorized !== false)
        )
          throw new Error("Mismatched board assessment");
        setResult({ scope, board });
      } else if (controlKey !== undefined) {
        const route =
          await window.jobApplyPro.workbench.previewApplicationRoute(
            run.id,
            controlKey,
            run.page_fingerprint,
          );
        if (!fresh()) return;
        if (
          route.source_page_fingerprint !== run.page_fingerprint ||
          route.source_url !== run.current_url ||
          route.source_portal !== run.portal ||
          route.control_key !== controlKey ||
          route.navigation_authorized !== false
        )
          throw new Error("Mismatched route");
        setResult({ scope, route });
      } else {
        const plan = await window.jobApplyPro.workbench.previewFullApplication(
          run.id,
          run.page_fingerprint,
        );
        if (!fresh()) return;
        if (
          plan.page_fingerprint !== run.page_fingerprint ||
          plan.portal !== run.portal ||
          plan.origin !== new URL(run.current_url).origin ||
          plan.execution_authorized !== false
        )
          throw new Error("Mismatched plan");
        setResult({ scope, plan });
      }
    } catch {
      if (fresh())
        setResult({
          scope,
          error:
            "Preview unavailable. Capture the current step and review again.",
        });
    } finally {
      if (fresh()) {
        lock.current = null;
        setPending(false);
      }
    }
  }
  const links = run.observed_controls.filter((item) => item.kind === "LINK");
  return (
    <section
      aria-label="Application route and full application plan"
      className="answer-entry field-binding-preview"
    >
      <strong>Application planning</strong>
      <p>
        A preview grants no execution permission. Eligible employer uploads and
        Next steps require separate native approval. Final submission is
        unavailable here.
      </p>
      <button
        type="button"
        disabled={!available || pending}
        onClick={() => void preview()}
      >
        Preview full application plan
      </button>
      {[
        "LINKEDIN",
        "DICE",
        "CAREERBUILDER",
        "INDEED",
        "GLASSDOOR",
        "MONSTER",
        "ZIPRECRUITER",
      ].includes(run.portal) ? (
        <button
          type="button"
          disabled={!available || pending}
          onClick={() => void preview(undefined, true)}
        >
          Inspect current board stage
        </button>
      ) : null}
      {links.map((link) => (
        <div key={link.control_key}>
          <span>{link.label || link.text || "Observed link"}</span>{" "}
          <button
            type="button"
            disabled={!available || pending}
            onClick={() => void preview(link.control_key)}
          >
            Inspect application route:{" "}
            {link.label || link.text || link.control_key}
          </button>
        </div>
      ))}
      {pending ? <p role="status">Reviewing current capture…</p> : null}
      {current?.error ? <p role="alert">{current.error}</p> : null}
      {current?.route ? (
        <section aria-label="Observed application route">
          <p>
            {current.route.application_mode} · {current.route.source_portal} →{" "}
            {current.route.target_portal}
          </p>
          <p>Exact employer destination: {current.route.target_url}</p>
          <p>Destination origin: {current.route.target_origin}</p>
          <p>
            {current.route.requires_origin_approval
              ? "Separate origin approval required."
              : "Origin already allowed; navigation is still not authorized."}
          </p>
          {current.route.missing_requirements.map((item, i) => (
            <p key={i}>{item}</p>
          ))}
        </section>
      ) : null}
      {current?.board ? (
        <section aria-label="Current board assessment">
          <p>
            {current.board.assessment.portal} / {current.board.assessment.stage}{" "}
            / {current.board.assessment.disposition}
          </p>
          <p>
            Read-only assessment. Live production compatibility is not
            validated.
          </p>
          {current.board.assessment.job ? (
            <p>
              Current job: {current.board.assessment.job.external_id} /{" "}
              {current.board.assessment.job.canonical_url}
            </p>
          ) : (
            <p>Current job identity unavailable.</p>
          )}
          {current.board.assessment.posting ? (
            <section aria-label="Observed job posting">
              <strong>{current.board.assessment.posting.title}</strong>
              <p>{current.board.assessment.posting.employer}</p>
              <p>{current.board.assessment.posting.location}</p>
              <p style={{ whiteSpace: "pre-wrap" }}>
                {current.board.assessment.posting.description}
              </p>
              {current.board.assessment.posting.requirements.map((item, i) => (
                <p key={i}>{item}</p>
              ))}
            </section>
          ) : null}
          {onImported &&
          current.board.assessment.posting &&
          current.board.assessment.stage === "JOB_DETAIL" ? (
            <BoardSavePanel
              review={current.board}
              run={run}
              workflow={workflow}
              disabled={!available || pending}
              onImported={onImported}
            />
          ) : null}
          {current.board.assessment.launch_routes.map((route) => (
            <div key={route.control_key}>
              <strong>{route.label}</strong>
              <p>Application mode: {route.mode}</p>
              <p>Observed destination: {route.target_url ?? "Not available"}</p>
              <p>
                {route.requires_origin_review
                  ? "Separate origin review required."
                  : "No navigation authorized by this assessment."}
              </p>
            </div>
          ))}
          {current.board.assessment.form ? (
            <section aria-label="Board form gaps">
              <p>
                {current.board.assessment.form.field_control_keys.length} fields
                / {current.board.assessment.form.upload_control_keys.length}{" "}
                uploads /{" "}
                {current.board.assessment.form.intervention_control_keys.length}{" "}
                intervention controls.
              </p>
              <p>
                {current.board.assessment.form.ready_for_reviewed_navigation
                  ? "Ready for separate navigation review."
                  : "Not ready for navigation."}
              </p>
              <p>
                Missing required controls:{" "}
                {current.board.assessment.form.unsatisfied_required_control_keys.join(
                  ", ",
                ) || "None observed"}
              </p>
              <p>
                Navigation control:{" "}
                {current.board.assessment.form.navigation_control_key ??
                  "None observed"}
              </p>
              <p>
                Final submission gate:{" "}
                {current.board.assessment.form.submission_control_key ??
                  "None observed"}
                . Submission unavailable here.
              </p>
            </section>
          ) : null}
          {current.board.assessment.reasons.map((reason, i) => (
            <p key={i}>{reason}</p>
          ))}
        </section>
      ) : null}
      {current?.plan ? (
        <section aria-label="Full application preview">
          <p>
            {current.plan.portal} · {current.plan.page_type} ·{" "}
            {current.plan.supported ? "Plan available" : "Unsupported form"}
          </p>
          <p>
            {current.plan.satisfied_required_count}/
            {current.plan.required_control_count} required controls satisfied.
          </p>
          <p>
            {current.plan.ready_to_advance
              ? "Ready for separate navigation review."
              : "Not ready to advance."}
          </p>
          {current.plan.controls.map((item) => (
            <div key={item.control_key}>
              <strong>{item.label}</strong>
              <p>
                {item.action} · {item.required ? "Required" : "Optional"} ·{" "}
                {item.reason}
              </p>
            </div>
          ))}
          <EmployerNativeStepControls
            plan={current.plan}
            run={run}
            workflow={workflow}
            disabled={!available || pending}
          />
          {current.plan.missing_requirements.map((item, i) => (
            <p key={i}>{item}</p>
          ))}
        </section>
      ) : null}
    </section>
  );
}
