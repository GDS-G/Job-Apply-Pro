import { useEffect, useRef, useState } from "react";
import type {
  LinkedInJobPostingReview,
  SupervisedPortalRunSnapshot,
  WorkflowRunSnapshot,
} from "@job-apply-pro/contracts";

export function LinkedInSavePanel({
  review,
  run,
  workflow,
  disabled,
  onImported,
}: {
  review: LinkedInJobPostingReview;
  run: SupervisedPortalRunSnapshot;
  workflow: WorkflowRunSnapshot;
  disabled: boolean;
  onImported: (workflow: WorkflowRunSnapshot) => void;
}) {
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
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
  const currentScope = useRef({ value: scope, revision: 0 });
  if (currentScope.current.value !== scope)
    currentScope.current = {
      value: scope,
      revision: currentScope.current.revision + 1,
    };
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    setPending(false);
    setNotice(null);
    setError(null);
  }, [scope]);
  const matched =
    run.workflow_id === workflow.workflow_id &&
    review.run_id === run.id &&
    review.browser_session_id === run.browser_session_id &&
    review.page_fingerprint === run.page_fingerprint &&
    review.source_url === run.current_url;
  async function save() {
    if (disabled || pending || !matched) return;
    const started = currentScope.current.revision;
    setPending(true);
    setNotice(null);
    setError(null);
    try {
      const result =
        await window.jobApplyPro.workbench.reviewAndSaveLinkedInJob({
          run_id: run.id,
          workflow_id: workflow.workflow_id,
          profile_id: workflow.profile_id,
          browser_session_id: run.browser_session_id,
          page_fingerprint: review.page_fingerprint,
        });
      if (!mounted.current || currentScope.current.revision !== started) return;
      if (!result) {
        setNotice("Local save cancelled.");
        return;
      }
      if (result.outcome === "IMPORTED" || result.outcome === "EXISTING") {
        if (
          !result.application ||
          !result.job ||
          !result.workflow ||
          result.job.source !== "linkedin-reviewed" ||
          result.job.external_id !== review.external_id ||
          result.job.source_url !== review.source_url ||
          result.job.description_hash !== review.description_hash ||
          result.job.title !== review.title ||
          result.job.employer !== review.employer ||
          result.job.location !== review.location ||
          result.application.job_id !== result.job.id ||
          result.application.id !== result.workflow.application_id ||
          result.application.workflow_id !== result.workflow.workflow_id ||
          result.application.profile_id !== workflow.profile_id ||
          result.workflow.profile_id !== workflow.profile_id
        ) {
          throw new Error(
            "The local saved job result did not match this reviewed posting and profile. Refresh local workflows before retrying.",
          );
        }
        onImported(result.workflow);
      } else {
        setNotice(result.notice);
      }
    } catch (caught) {
      if (mounted.current && currentScope.current.revision === started)
        setError(
          caught instanceof Error
            ? caught.message
            : "Local save could not be confirmed. Refresh local workflows before retrying.",
        );
    } finally {
      if (mounted.current && currentScope.current.revision === started)
        setPending(false);
    }
  }
  return (
    <section aria-label="Save reviewed LinkedIn job locally">
      <p>
        Save this exact posting to review its requirements, candidate evidence
        and resume choice in a local application workspace.
      </p>
      <button
        className="button button--primary"
        type="button"
        disabled={disabled || pending || !matched}
        onClick={() => void save()}
      >
        Review &amp; save locally
      </button>
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
