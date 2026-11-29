import { useEffect, useRef, useState } from "react";
import type {
  CapturedSearchReviewResult,
  SearchConfiguration,
  SupervisedPortalRunSnapshot,
} from "@job-apply-pro/contracts";
export function CapturedSearchReviewPanel({
  profileId,
  configuration,
}: {
  profileId: string;
  configuration: SearchConfiguration;
}) {
  const [runs, setRuns] = useState<SupervisedPortalRunSnapshot[]>([]),
    [policyId, setPolicyId] = useState(""),
    [runId, setRunId] = useState("");
  const [result, setResult] = useState<CapturedSearchReviewResult | null>(null),
    [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef(false),
    generation = useRef(0);
  const api = window.jobApplyPro.workbench;
  useEffect(() => {
    generation.current++;
    pending.current = false;
    setBusy(false);
    setRuns([]);
    setResult(null);
    setError("");
    setPolicyId("");
    setRunId("");
    return () => {
      generation.current++;
    };
  }, [profileId, configuration]);
  async function perform(review: boolean) {
    if (pending.current) return;
    const current = generation.current;
    pending.current = true;
    setBusy(true);
    setResult(null);
    setError("");
    try {
      if (!review) {
        const [all, workflows] = await Promise.all([
          api.listSupervisedPortalRuns(),
          api.listWorkflows(),
        ]);
        if (current === generation.current) {
          setRuns(
            all.filter((r) =>
              workflows.some(
                (w) =>
                  w.workflow_id === r.workflow_id && w.profile_id === profileId,
              ),
            ),
          );
          setRunId("");
        }
      } else {
        const policy = configuration.policies.find(
            (p) => p.policy.id === policyId,
          ),
          run = runs.find((r) => r.id === runId);
        if (!policy || !run)
          throw new Error("Select a saved policy and captured run");
        const value = await api.reviewCapturedSearch(profileId, {
          reference: { policy_id: policy.policy.id, revision: policy.revision },
          run_id: run.id,
          browser_session_id: run.browser_session_id,
          page_fingerprint: run.page_fingerprint,
        });
        if (current === generation.current) setResult(value);
      }
    } catch {
      if (current === generation.current)
        setError(
          "Captured results could not be reviewed. The enabled policy, exact saved URL, candidate, browser profile, session, and fresh complete capture must match. Refresh the local captured run before retrying.",
        );
    } finally {
      if (current === generation.current) {
        pending.current = false;
        setBusy(false);
      }
    }
  }
  function change(set: (value: string) => void, value: string) {
    generation.current++;
    set(value);
    setResult(null);
    setError("");
  }
  return (
    <section aria-label="Review captured search results">
      <h3>Review captured search results</h3>
      <p>
        This reads one already captured page, up to the policy result limit. It
        never refreshes the browser, visits another page, follows pagination, or
        creates applications. Greenhouse board-token API searches are not
        handled by this capture review.
      </p>
      <button type="button" disabled={busy} onClick={() => void perform(false)}>
        Load local captured runs
      </button>
      <label>
        Saved policy for capture
        <select
          disabled={busy}
          value={policyId}
          onChange={(e) => change(setPolicyId, e.target.value)}
        >
          <option value="">Choose enabled saved search</option>
          {configuration.policies
            .filter((p) => p.policy.enabled && p.policy.saved_search_url)
            .map((p) => (
              <option key={p.policy.id} value={p.policy.id}>
                {p.policy.portal}: {p.policy.saved_search_url} (revision{" "}
                {p.revision})
              </option>
            ))}
        </select>
      </label>
      <label>
        Existing captured run
        <select
          disabled={busy}
          value={runId}
          onChange={(e) => change(setRunId, e.target.value)}
        >
          <option value="">Choose local run for this candidate</option>
          {runs.map((r) => (
            <option key={r.id} value={r.id}>
              {r.portal}: {r.current_url} ({r.state})
            </option>
          ))}
        </select>
      </label>
      <button
        type="button"
        disabled={busy || !policyId || !runId}
        onClick={() => void perform(true)}
      >
        Review cached results
      </button>
      {error && <p role="alert">{error}</p>}
      {result && (
        <div role="status">
          <p>
            Cached capture: {result.captured_at}. Reviewed{" "}
            {result.pages_observed} page, {result.listings.length} listings.{" "}
            {result.truncated
              ? "Additional results or pages were not reviewed."
              : "No additional results reported by this capture."}
          </p>
          <p>
            No navigation performed. No applications created. A filter match is
            not application approval.
          </p>
          <ul>
            {result.listings.map((item) => (
              <li key={item.evidence.canonical_url}>
                <strong>{item.evidence.title ?? "Unknown title"}</strong> at{" "}
                {item.evidence.employer ?? "Unknown employer"}:{" "}
                {item.assessment.outcome}.{" "}
                {Object.entries(item.assessment.fields)
                  .map(([field, outcome]) => `${field}: ${outcome}`)
                  .join("; ")}
                <p>{item.evidence.canonical_url}</p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
