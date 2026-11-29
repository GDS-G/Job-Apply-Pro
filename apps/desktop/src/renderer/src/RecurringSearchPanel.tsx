import { RecurringPreparationPanel } from "./RecurringPreparationPanel";
import { useEffect, useRef, useState } from "react";
import type {
  RecurringSearchCommand,
  RecurringSearchGrant,
  RecurringSearchOccurrence,
  SearchExecutionView,
} from "@job-apply-pro/contracts";
export function RecurringSearchPanel({
  profileId,
  executions,
  onSelectWorkflow,
}: {
  profileId: string;
  executions: SearchExecutionView[];
  onSelectWorkflow?: ((workflowId: string) => void) | undefined;
}) {
  const api = window.jobApplyPro.workbench;
  const [source, setSource] = useState(""),
    [zone, setZone] = useState("UTC"),
    [time, setTime] = useState("09:00"),
    [days, setDays] = useState([0, 1, 2, 3, 4]),
    [expiry, setExpiry] = useState(""),
    [runs, setRuns] = useState(7),
    [limit, setLimit] = useState(20);
  const [grants, setGrants] = useState<RecurringSearchGrant[]>([]),
    [history, setHistory] = useState<RecurringSearchOccurrence[]>([]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const pending = useRef(false),
    generation = useRef(0);
  useEffect(() => {
    generation.current++;
    pending.current = false;
    setSource("");
    setGrants([]);
    setHistory([]);
    setBusy(false);
    setError("");
    setZone("UTC");
    setTime("09:00");
    setDays([0, 1, 2, 3, 4]);
    setExpiry("");
    setRuns(7);
    setLimit(20);
    return () => {
      generation.current++;
      void api.cancelRecurringSearchReview(profileId).catch(() => undefined);
    };
  }, [api, profileId]);
  async function perform(
    op: "load" | "review" | "history" | "PAUSE" | "REVOKE",
    grant?: RecurringSearchGrant,
  ) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    const current = generation.current;
    try {
      if (op === "load") {
        const rows = await api.listRecurringSearches(profileId);
        if (current === generation.current)
          setGrants(rows.filter((g) => g.profile_id === profileId));
        return;
      }
      if (op === "history") {
        const rows = await api.listRecurringSearchOccurrences(
          profileId,
          grant!.id,
        );
        if (current === generation.current)
          setHistory(
            rows.filter(
              (r) => r.profile_id === profileId && r.grant_id === grant!.id,
            ),
          );
        return;
      }
      const [hour = NaN, minute = NaN] = time.split(":").map(Number);
      const command: RecurringSearchCommand = {
        source_execution_id: source,
        time_zone: zone,
        hour,
        minute,
        weekdays: days,
        expires_at: expiry,
        max_runs: runs,
        max_results_per_run: limit,
      };
      const result =
        op === "review"
          ? await api.reviewRecurringSearch(profileId, command)
          : await api.controlRecurringSearch(profileId, grant!.id, {
              expected_revision: grant!.revision,
              action: op,
            });
      if (
        current === generation.current &&
        result &&
        result.profile_id === profileId
      )
        setGrants((prior) => [
          result,
          ...prior.filter((g) => g.id !== result.id),
        ]);
    } catch {
      if (current === generation.current)
        setError(
          "Recurring search was not confirmed. Load recurring history to inspect the current state before retrying. Uncertain actions are never retried automatically.",
        );
    } finally {
      if (current === generation.current) {
        pending.current = false;
        setBusy(false);
      }
    }
  }
  return (
    <section aria-label="Recurring read-only saved searches">
      <h3>Recurring read-only saved searches</h3>
      <p>
        Capture a reviewed saved search, then close its search browser before
        creating this permission within five minutes of capture. Expiry must be
        within 31 days. The app must remain open. No missed catch-up; restart
        requires a fresh account capture and new review. This queues local
        matches only, never applications or submissions. Resume requires a new
        review.
      </p>
      <fieldset disabled={busy}>
        <legend>Exact recurring search scope</legend>
        <label>
          Reviewed source capture
          <select value={source} onChange={(e) => setSource(e.target.value)}>
            <option value="">Choose completed capture</option>
            {executions
              .filter(
                (e) =>
                  e.profile_id === profileId &&
                  e.state === "COMPLETED" &&
                  e.result &&
                  e.scope.policy.policy.max_pages === 1,
              )
              .map((e) => (
                <option key={e.id} value={e.id}>
                  {e.scope.policy.policy.portal}:{" "}
                  {e.scope.policy.policy.saved_search_url} ({e.id})
                </option>
              ))}
          </select>
        </label>
        <label>
          Time zone (IANA)
          <input value={zone} onChange={(e) => setZone(e.target.value)} />
        </label>
        <label>
          Local run time
          <input
            type="time"
            value={time}
            onChange={(e) => setTime(e.target.value)}
          />
        </label>
        {[
          "Monday",
          "Tuesday",
          "Wednesday",
          "Thursday",
          "Friday",
          "Saturday",
          "Sunday",
        ].map((day, i) => (
          <label key={day}>
            <input
              type="checkbox"
              checked={days.includes(i)}
              onChange={(e) =>
                setDays((prior) =>
                  e.target.checked
                    ? [...prior, i].sort()
                    : prior.filter((d) => d !== i),
                )
              }
            />
            {day}
          </label>
        ))}
        <label>
          Expiry (ISO timestamp with time zone)
          <input
            placeholder="2026-11-14T18:00:00Z"
            value={expiry}
            onChange={(e) => setExpiry(e.target.value)}
          />
        </label>
        <label>
          Maximum runs
          <input
            type="number"
            min={1}
            max={31}
            value={runs}
            onChange={(e) => setRuns(Number(e.target.value))}
          />
        </label>
        <label>
          Results per run
          <input
            type="number"
            min={1}
            max={100}
            value={limit}
            onChange={(e) => setLimit(Number(e.target.value))}
          />
        </label>
        <button
          type="button"
          disabled={!source || !expiry || !days.length}
          onClick={() => void perform("review")}
        >
          Review recurring read-only permission
        </button>
      </fieldset>
      <button
        type="button"
        disabled={busy}
        onClick={() => void perform("load")}
      >
        Load recurring history
      </button>
      {error && <p role="alert">{error}</p>}
      <ul>
        {grants.map((g) => (
          <li key={g.id}>
            <p>
              {g.scope.policy.policy.saved_search_url}: {g.state}.{" "}
              {g.schedule.time_zone} {String(g.schedule.hour).padStart(2, "0")}:
              {String(g.schedule.minute).padStart(2, "0")}. Up to {g.max_runs}{" "}
              runs, {g.max_results_per_run} results each. Expires {g.expires_at}
              .
            </p>
            {g.hold_reason && <p>Hold: {g.hold_reason}</p>}
            <button disabled={busy} onClick={() => void perform("history", g)}>
              Load results for {g.id}
            </button>
            {g.state === "ACTIVE" && (
              <button disabled={busy} onClick={() => void perform("PAUSE", g)}>
                Pause {g.id}
              </button>
            )}
            {!["REVOKED", "EXHAUSTED"].includes(g.state) && (
              <button disabled={busy} onClick={() => void perform("REVOKE", g)}>
                Revoke {g.id}
              </button>
            )}
          </li>
        ))}
      </ul>
      <RecurringPreparationPanel
        key={profileId}
        profileId={profileId}
        occurrences={history}
        onSelectWorkflow={onSelectWorkflow}
      />
      <div aria-label="Local recurring discovery queue">
        {history.map((r) => (
          <article key={r.id}>
            <p>
              {r.occurrence.scheduled_at}: {r.state}. {r.hold_reason} No
              applications created.
            </p>
            {r.truncated && (
              <p>Result limit reached. Further pages were not read.</p>
            )}
            <ul>
              {r.listings.map((l, i) => (
                <li key={`${l.canonical_identity}:${i}`}>
                  {l.evidence.title ?? "Unknown title"} at{" "}
                  {l.evidence.employer ?? "Unknown employer"}: {l.disposition}.{" "}
                  {l.evidence.canonical_url}
                  <p>
                    {Object.entries(l.assessment.fields)
                      .map(([k, v]) => `${k}: ${v}`)
                      .join("; ")}
                  </p>
                </li>
              ))}
            </ul>
          </article>
        ))}
      </div>
    </section>
  );
}
