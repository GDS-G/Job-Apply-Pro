import { RecurringSearchPanel } from "./RecurringSearchPanel";
import { useEffect, useRef, useState } from "react";
import type {
  SearchConfiguration,
  SearchExecutionView,
} from "@job-apply-pro/contracts";

export function LiveSearchPanel({
  profileId,
  configuration,
  onSelectWorkflow,
}: {
  profileId: string;
  configuration: SearchConfiguration;
  onSelectWorkflow?: ((workflowId: string) => void) | undefined;
}) {
  const api = window.jobApplyPro.workbench;
  const [policyId, setPolicyId] = useState("");
  const [executions, setExecutions] = useState<SearchExecutionView[]>([]);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const generation = useRef(0),
    pending = useRef(false);
  useEffect(() => {
    generation.current++;
    pending.current = false;
    setPolicyId("");
    setExecutions([]);
    setBusy(false);
    setError("");
    return () => {
      generation.current++;
      void api.cancelSearchExecutionReview(profileId).catch(() => undefined);
    };
  }, [profileId, configuration, api]);
  async function perform(
    operation: "load" | "open" | "capture" | "close",
    executionId?: string,
  ) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    const current = generation.current;
    try {
      if (operation === "load") {
        const results = await api.listSearchExecutions(profileId);
        if (current === generation.current)
          setExecutions(results.filter((r) => r.profile_id === profileId));
        return;
      }
      const policy = configuration.policies.find(
        (p) => p.policy.id === policyId,
      );
      let result: SearchExecutionView | null;
      if (operation === "open") {
        if (!policy) throw new Error("Select an enabled saved search.");
        result = await api.reviewAndOpenSearch(profileId, {
          policy_id: policy.policy.id,
          revision: policy.revision,
        });
      } else {
        if (!executionId) throw new Error("Select a search execution.");
        result =
          operation === "capture"
            ? await api.reviewAndCaptureSearch(profileId, executionId)
            : await api.closeSearchExecution(profileId, executionId);
      }
      if (
        current === generation.current &&
        result &&
        result.profile_id === profileId
      ) {
        setExecutions((prior) => [
          result!,
          ...prior.filter((r) => r.id !== result!.id),
        ]);
      }
    } catch {
      if (current === generation.current)
        setError(
          "The exact saved-search review or browser context is unavailable. Load search history and inspect the hold before retrying. A lost launch response is not retried automatically.",
        );
    } finally {
      if (current === generation.current) {
        pending.current = false;
        setBusy(false);
      }
    }
  }
  return (
    <section aria-label="Run a reviewed saved search">
      <h3>Run a reviewed saved search</h3>
      <p>
        Open the exact saved URL, review the visible existing account, then
        capture one page. This works before any job or application exists.
        Recurring discovery requires its own separate review below. No form
        filling, pagination, job import or applications are performed.
      </p>
      <label>
        Saved policy to open
        <select
          disabled={busy}
          value={policyId}
          onChange={(event) => {
            setPolicyId(event.target.value);
            setError("");
            void api
              .cancelSearchExecutionReview(profileId)
              .catch(() => undefined);
          }}
        >
          <option value="">Choose enabled saved search</option>
          {configuration.policies
            .filter(
              (p) =>
                p.policy.enabled &&
                p.policy.saved_search_url &&
                p.policy.portal !== "GREENHOUSE",
            )
            .map((p) => (
              <option key={p.policy.id} value={p.policy.id}>
                {p.policy.portal}: {p.policy.saved_search_url} (revision{" "}
                {p.revision})
              </option>
            ))}
        </select>
      </label>
      <button
        type="button"
        disabled={busy || !policyId}
        onClick={() => void perform("open")}
      >
        Review and open saved search
      </button>
      <button
        type="button"
        disabled={busy}
        onClick={() => void perform("load")}
      >
        Load search execution history
      </button>
      {error && <p role="alert">{error}</p>}
      <ul>
        {executions.map((execution) => (
          <li key={execution.id}>
            <p>
              {execution.scope.policy.policy.portal}:{" "}
              {execution.scope.policy.policy.saved_search_url}. State:{" "}
              {execution.state}.
            </p>
            {execution.hold_reason && (
              <p role="status">
                Hold: {execution.hold_reason}. Review current context before
                proceeding.
              </p>
            )}
            {execution.state === "AWAITING_ACCOUNT" && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void perform("capture", execution.id)}
              >
                Review account and capture one page
              </button>
            )}
            {execution.state !== "PREPARED" && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void perform("close", execution.id)}
              >
                Close search browser
              </button>
            )}
            {execution.result && (
              <div role="status">
                <p>
                  Captured {execution.result.listings.length} listings at{" "}
                  {execution.result.captured_at}.{" "}
                  {execution.result.truncated
                    ? "Additional results or pages were not captured."
                    : "One complete structured page was reviewed."}{" "}
                  No applications created.
                </p>
                {execution.result.holds.length > 0 && (
                  <p>
                    Holds: {execution.result.holds.join(", ")}. UNKNOWN results
                    are not eligible.
                  </p>
                )}
                <ul>
                  {execution.result.listings.map((item) => (
                    <li key={item.evidence.canonical_url}>
                      <strong>{item.evidence.title ?? "Unknown title"}</strong>{" "}
                      at {item.evidence.employer ?? "Unknown employer"}:{" "}
                      {item.assessment.outcome}.
                      <p>
                        {Object.entries(item.assessment.fields)
                          .map(([field, value]) => `${field}: ${value}`)
                          .join("; ")}
                      </p>
                      <p>{item.evidence.canonical_url}</p>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </li>
        ))}
      </ul>
      <RecurringSearchPanel
        key={profileId + JSON.stringify(configuration)}
        profileId={profileId}
        executions={executions}
        onSelectWorkflow={onSelectWorkflow}
      />
    </section>
  );
}
