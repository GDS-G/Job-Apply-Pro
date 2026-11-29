import { useEffect, useRef, useState } from "react";
import type {
  RecurringConfiguration,
  DailyWorkflowSchedule,
} from "@job-apply-pro/contracts";
export function RecurringConfigurationPanel({
  profileId,
}: {
  profileId: string;
}) {
  const [snapshot, setSnapshot] = useState<RecurringConfiguration | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const generation = useRef(0);
  const pending = useRef(false);
  useEffect(() => {
    const current = ++generation.current;
    setSnapshot(null);
    setError("");
    setBusy(false);
    pending.current = false;
    void window.jobApplyPro.workbench.getRecurringConfiguration(profileId).then(
      (value) => {
        if (generation.current === current) setSnapshot(value);
      },
      () => {
        if (generation.current === current)
          setError("Could not load recurring configuration.");
      },
    );
    return () => {
      generation.current++;
    };
  }, [profileId]);
  async function reload() {
    if (pending.current) return;
    const current = generation.current;
    pending.current = true;
    setBusy(true);
    try {
      const value =
        await window.jobApplyPro.workbench.getRecurringConfiguration(profileId);
      if (current === generation.current) {
        setSnapshot(value);
        setError("");
      }
    } catch {
      if (current === generation.current)
        setError("Could not reload configuration.");
    } finally {
      if (current === generation.current) {
        pending.current = false;
        setBusy(false);
      }
    }
  }
  async function save(form: HTMLFormElement, kind: "schedule" | "budget") {
    if (!snapshot || pending.current) return;
    const current = generation.current;
    const data = new FormData(form);
    pending.current = true;
    setBusy(true);
    setError("");
    try {
      if (kind === "budget") {
        await window.jobApplyPro.workbench.saveRecurringBudget(profileId, {
          expected_revision: snapshot.budget?.revision ?? 0,
          max_dispatches_per_utc_day: Number(data.get("cap")),
        });
      } else {
        const existing = snapshot.schedules.find(
          (s) => s.policy.id === data.get("scheduleId"),
        );
        const policy: DailyWorkflowSchedule = {
          id: existing?.policy.id ?? crypto.randomUUID(),
          profile_id: profileId,
          enabled: data.get("enabled") === "on",
          time_zone: String(data.get("zone")),
          hour: Number(data.get("hour")),
          minute: Number(data.get("minute")),
          weekdays: data.getAll("weekday").map(Number),
          max_catch_up_days: Number(data.get("catchup")),
          max_jobs_per_run: Number(data.get("jobs")),
        };
        await window.jobApplyPro.workbench.saveRecurringSchedule(profileId, {
          policy,
          expected_revision: existing?.revision ?? 0,
        });
      }
      const next =
        await window.jobApplyPro.workbench.getRecurringConfiguration(profileId);
      if (current === generation.current) setSnapshot(next);
    } catch {
      if (current === generation.current)
        setError(
          "Could not save. Configuration may have changed. Reload before retrying.",
        );
    } finally {
      if (current === generation.current) {
        pending.current = false;
        setBusy(false);
      }
    }
  }
  return (
    <section className="panel" aria-label="Recurring workflow configuration">
      <h2>Recurring workflow configuration</h2>
      <p>
        Saving a schedule or budget does not execute applications. Exact
        reviewed step grants and app-wide polling require separate
        authorization.
      </p>
      {error && <p role="alert">{error}</p>}
      <button type="button" disabled={busy} onClick={() => void reload()}>
        Reload configuration
      </button>
      {snapshot && (
        <>
          <form
            key={`budget-${snapshot.budget?.revision ?? 0}`}
            onSubmit={(e) => {
              e.preventDefault();
              void save(e.currentTarget, "budget");
            }}
          >
            <label>
              Maximum dispatches per UTC day
              <input
                name="cap"
                type="number"
                min="0"
                max="100"
                required
                defaultValue={snapshot.budget?.max_dispatches_per_utc_day ?? 0}
              />
            </label>
            <button disabled={busy} type="submit">
              Save budget
            </button>
          </form>
          {[...snapshot.schedules, { policy: null, revision: 0 }].map(
            ({ policy, revision }) => (
              <form
                key={`${policy?.id ?? "new"}-${revision}`}
                onSubmit={(e) => {
                  e.preventDefault();
                  void save(e.currentTarget, "schedule");
                }}
              >
                <h3>{policy ? "Saved schedule" : "New schedule"}</h3>
                <input
                  type="hidden"
                  name="scheduleId"
                  value={policy?.id ?? ""}
                />
                <label>
                  <input
                    name="enabled"
                    type="checkbox"
                    defaultChecked={policy?.enabled ?? false}
                  />
                  Enable saved schedule policy
                </label>
                <label>
                  IANA time zone
                  <input
                    name="zone"
                    required
                    defaultValue={policy?.time_zone ?? "UTC"}
                  />
                </label>
                <label>
                  Hour
                  <input
                    name="hour"
                    type="number"
                    min="0"
                    max="23"
                    required
                    defaultValue={policy?.hour ?? 9}
                  />
                </label>
                <label>
                  Minute
                  <input
                    name="minute"
                    type="number"
                    min="0"
                    max="59"
                    required
                    defaultValue={policy?.minute ?? 0}
                  />
                </label>
                <fieldset>
                  <legend>Weekdays</legend>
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
                        name="weekday"
                        type="checkbox"
                        value={i}
                        defaultChecked={policy?.weekdays.includes(i) ?? true}
                      />
                      {day}
                    </label>
                  ))}
                </fieldset>
                <label>
                  Catch-up days
                  <input
                    name="catchup"
                    type="number"
                    min="0"
                    max="7"
                    required
                    defaultValue={policy?.max_catch_up_days ?? 0}
                  />
                </label>
                <label>
                  Maximum jobs per run
                  <input
                    name="jobs"
                    type="number"
                    min="1"
                    max="100"
                    required
                    defaultValue={policy?.max_jobs_per_run ?? 20}
                  />
                </label>
                <button disabled={busy} type="submit">
                  Save schedule
                </button>
              </form>
            ),
          )}
          <h3>Offline fixture run summaries</h3>
          {snapshot.summaries.length === 0 && (
            <p>
              No offline fixture runs recorded. Exact scheduled-step reports
              appear separately.
            </p>
          )}
          {snapshot.summaries.map((run) => (
            <article key={run.occurrence.id}>
              <h4>
                {run.occurrence.local_date}: {run.status}
              </h4>
              <p>
                Fixture attempts: {run.submission_attempted}; fixture
                confirmations: {run.submission_confirmed}; uncertain dispatches:{" "}
                {run.unknown_dispatches}; errors: {run.errors}; review required:{" "}
                {run.review_required}; cap deferred: {run.cap_deferred}.
              </p>
              <ul>
                {run.notices.map((notice, i) => (
                  <li key={i}>
                    {notice.reason}: {notice.next_action}
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </>
      )}
    </section>
  );
}
