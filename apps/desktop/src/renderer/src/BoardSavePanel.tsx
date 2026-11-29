import { useEffect, useRef, useState } from "react";
import type {
  SupervisedBoardAssessment,
  SupervisedPortalRunSnapshot,
  WorkflowRunSnapshot,
} from "@job-apply-pro/contracts";

export function BoardSavePanel({
  review,
  run,
  workflow,
  disabled,
  onImported,
}: {
  review: SupervisedBoardAssessment;
  run: SupervisedPortalRunSnapshot;
  workflow: WorkflowRunSnapshot;
  disabled: boolean;
  onImported: (workflow: WorkflowRunSnapshot) => void;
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
    review.review_fingerprint,
  ]);
  const revision = useRef({ scope, id: 0 });
  if (revision.current.scope !== scope)
    revision.current = { scope, id: revision.current.id + 1 };
  const mounted = useRef(true),
    lock = useRef<number | null>(null);
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    lock.current = null;
    setPending(false);
    setNotice(null);
    setError(null);
  }, [scope]);
  const assessment = review.assessment,
    posting = assessment.posting;
  const sourceKind = (
    {
      LINKEDIN: "linkedin-reviewed",
      INDEED: "indeed-reviewed",
      DICE: "dice-reviewed",
      CAREERBUILDER: "careerbuilder-reviewed",
      MONSTER: "monster-reviewed",
      GLASSDOOR: "glassdoor-reviewed",
      ZIPRECRUITER: "ziprecruiter-reviewed",
    } as Record<string, string>
  )[run.portal];
  const matched =
    !!sourceKind &&
    !!posting &&
    assessment.stage === "JOB_DETAIL" &&
    assessment.portal === run.portal &&
    assessment.source_url === run.current_url &&
    assessment.page_fingerprint === run.page_fingerprint &&
    review.run_id === run.id &&
    review.browser_session_id === run.browser_session_id &&
    review.read_only === true &&
    run.workflow_id === workflow.workflow_id &&
    run.state === "AWAITING_USER" &&
    run.intervention_reasons.length === 1 &&
    run.intervention_reasons[0] === "USER_TAKEOVER" &&
    posting.source_url === run.current_url &&
    posting.external_id === assessment.job?.external_id;
  async function save() {
    const id = revision.current.id;
    if (disabled || !matched || !posting || lock.current === id) return;
    lock.current = id;
    setPending(true);
    setNotice(null);
    setError(null);
    const fresh = () => mounted.current && revision.current.id === id;
    try {
      const result = await window.jobApplyPro.workbench.reviewAndSaveBoardJob({
        run_id: run.id,
        workflow_id: workflow.workflow_id,
        profile_id: workflow.profile_id,
        browser_session_id: run.browser_session_id,
        page_fingerprint: run.page_fingerprint,
      });
      if (!fresh()) return;
      if (!result) {
        setNotice("Local save cancelled.");
        return;
      }
      if (result.outcome === "IMPORTED" || result.outcome === "EXISTING") {
        if (
          !result.application ||
          !result.job ||
          !result.workflow ||
          result.job.source !== sourceKind ||
          result.job.external_id !== posting.external_id ||
          result.job.source_url !== posting.source_url ||
          result.job.title !== posting.title ||
          result.job.employer !== posting.employer ||
          result.job.location !== posting.location ||
          result.application.job_id !== result.job.id ||
          result.application.id !== result.workflow.application_id ||
          result.application.workflow_id !== result.workflow.workflow_id ||
          result.application.profile_id !== workflow.profile_id ||
          result.workflow.profile_id !== workflow.profile_id
        )
          throw new Error("Mismatched saved board result");
        onImported(result.workflow);
      } else if (
        result.outcome === "STALE_REVIEW" ||
        result.outcome === "SOURCE_CHANGED"
      ) {
        setNotice(
          "The posting changed. Capture and inspect the current board stage before saving again.",
        );
      } else throw new Error("Unknown local save result");
    } catch {
      if (fresh())
        setError(
          "Local save could not be confirmed. Refresh local workflows and capture the current posting before retrying.",
        );
    } finally {
      if (fresh()) {
        lock.current = null;
        setPending(false);
      }
    }
  }
  return (
    <section aria-label="Save reviewed board job locally">
      <p>
        Save this exact posting to review requirements, candidate evidence and
        resume choice in a local application workspace.
      </p>
      <button
        type="button"
        disabled={disabled || pending || !matched}
        onClick={() => void save()}
      >
        Review &amp; save board job locally
      </button>
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
