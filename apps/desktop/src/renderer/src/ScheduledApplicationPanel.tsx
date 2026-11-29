import { useEffect, useRef, useState } from "react";
import type {
  ApplicationAuthorization,
  JobReadinessSnapshot,
  ScheduleConfiguration,
  ScheduledApplicationGrant,
  ScheduledApplicationReviewScope,
} from "@job-apply-pro/contracts";

export function ScheduledApplicationPanel({
  snapshot,
  disabled,
}: {
  snapshot: JobReadinessSnapshot;
  disabled: boolean;
}) {
  const api = window.jobApplyPro.workbench;
  const scope = {
    profile_id: snapshot.profile_id,
    application_id: snapshot.application_id,
  };
  const identity = JSON.stringify([
    scope,
    snapshot.workflow_id,
    snapshot.status,
    snapshot.source_fingerprint,
    snapshot.selection_review,
    disabled,
  ]);
  const generation = useRef({ identity, value: 0 });
  if (generation.current.identity !== identity)
    generation.current = { identity, value: generation.current.value + 1 };
  const mounted = useRef(true),
    active = useRef<ScheduledApplicationReviewScope | null>(null),
    lock = useRef(false);
  const [pending, setPending] = useState(false),
    [error, setError] = useState<string | null>(null),
    [notice, setNotice] = useState<string | null>(null);
  const [scheduleId, setScheduleId] = useState(""),
    [authorityId, setAuthorityId] = useState("");
  const [loaded, setLoaded] = useState<{
    identity: string;
    schedules: ScheduleConfiguration[];
    authorities: ApplicationAuthorization[];
    grants: ScheduledApplicationGrant[];
  } | null>(null);
  const data = loaded?.identity === identity ? loaded : null;
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    setLoaded(null);
    setScheduleId("");
    setAuthorityId("");
    setError(null);
    setNotice(null);
    setPending(false);
    lock.current = false;
    return () => {
      const previous = active.current;
      active.current = null;
      if (previous)
        void api.cancelScheduledApplicationReview(previous).catch(() => {});
    };
  }, [identity, api]);
  async function load(fresh: () => boolean) {
    const [configuration, authorities, grants] = await Promise.all([
      api.getRecurringConfiguration(scope.profile_id),
      api.listApplicationAuthorities(scope),
      api.listScheduledApplications(scope),
    ]);
    if (!fresh()) return;
    if (
      configuration.schedules.some(
        (s) => s.policy.profile_id !== scope.profile_id,
      ) ||
      authorities.some(
        (a) =>
          a.context.profile_id !== scope.profile_id ||
          a.context.application_id !== scope.application_id,
      ) ||
      grants.some(
        (g) =>
          g.preview.profile_id !== scope.profile_id ||
          g.preview.application_id !== scope.application_id ||
          (g.report && g.report.submitted !== false),
      )
    )
      throw new Error("Scheduled application scope changed.");
    setLoaded({
      identity,
      schedules: configuration.schedules.filter((s) => s.policy.enabled),
      authorities: authorities.filter(
        (a) =>
          a.status === "ACTIVE" &&
          Date.parse(a.request.expires_at) > Date.now(),
      ),
      grants,
    });
  }
  async function act(
    operation: (
      fresh: () => boolean,
      review: ScheduledApplicationReviewScope,
    ) => Promise<void>,
  ) {
    if (disabled || lock.current) return;
    lock.current = true;
    const token = generation.current.value,
      review = { ...scope, review_id: crypto.randomUUID() };
    active.current = review;
    setPending(true);
    setError(null);
    setNotice(null);
    const fresh = () => mounted.current && generation.current.value === token;
    try {
      await operation(fresh, review);
    } catch {
      if (fresh())
        setError(
          "Scheduled application needs attention. Refresh its status before another action; no operation is retried automatically.",
        );
    } finally {
      if (active.current?.review_id === review.review_id) active.current = null;
      if (fresh()) {
        lock.current = false;
        setPending(false);
      }
    }
  }
  const selected = data?.authorities.find((a) => a.id === authorityId);
  return (
    <section aria-label="Scheduled application continuation">
      <h3>Schedule an approved application</h3>
      <p>
        Run one existing bounded application authority when due while this app
        stays open. It can fill reviewed answers, attach the pinned resume and
        follow supported Next steps. It stops at final review, unknown
        questions, account challenges or uncertain effects. No new search,
        new-job approval, final submission or automatic retry.
      </p>
      <button
        disabled={disabled || pending}
        onClick={() => void act((fresh) => load(fresh))}
      >
        Refresh scheduled applications
      </button>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {data && (
        <>
          <label>
            Enabled application schedule
            <select
              value={scheduleId}
              disabled={disabled || pending}
              onChange={(e) => setScheduleId(e.target.value)}
            >
              <option value="">Choose a saved enabled schedule</option>
              {data.schedules.map((s) => (
                <option key={s.policy.id} value={s.policy.id}>
                  {s.policy.hour}:{String(s.policy.minute).padStart(2, "0")}{" "}
                  {s.policy.time_zone} (revision {s.revision})
                </option>
              ))}
            </select>
          </label>
          <label>
            Existing approved application authority
            <select
              value={authorityId}
              disabled={disabled || pending}
              onChange={(e) => setAuthorityId(e.target.value)}
            >
              <option value="">Choose an active application authority</option>
              {data.authorities.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.context.portal} / {a.context.profile_name} / {a.id}{" "}
                  (revision {a.revision})
                </option>
              ))}
            </select>
          </label>
          <button
            disabled={
              disabled ||
              pending ||
              snapshot.status !== "READY" ||
              !selected ||
              !data.schedules.some((s) => s.policy.id === scheduleId)
            }
            onClick={() =>
              void act(async (fresh, review) => {
                if (!selected) return;
                const result = await api.approveScheduledApplication({
                  ...review,
                  schedule_id: scheduleId,
                  authorization_id: selected.id,
                  expected_authorization_revision: selected.revision,
                });
                if (!fresh()) return;
                setNotice(
                  result
                    ? "Application scheduled once. If already due, it may start immediately. Keep the app open and refresh to see its report."
                    : "Scheduled application review cancelled.",
                );
                if (result) await load(fresh);
              })
            }
          >
            Review and schedule this application once
          </button>
          {!data.schedules.length && (
            <p>
              Save and enable a candidate schedule with a positive daily budget
              first.
            </p>
          )}
          {!data.authorities.length && (
            <p>Create a bounded application authority before scheduling it.</p>
          )}
          <ul>
            {data.grants.map((g) => (
              <li key={g.id}>
                <strong>
                  {g.current_runtime === false && g.state === "PENDING"
                    ? "Restart review required"
                    : g.state}
                </strong>{" "}
                · Due {g.preview.occurrence.scheduled_at} · Grant {g.id}
                {g.report && (
                  <p>
                    {g.report.verified_steps} verified steps · {g.report.reason}{" "}
                    · Not submitted
                  </p>
                )}
                {g.reason && !g.report && <p>{g.reason}</p>}
                {["PENDING", "ADMITTED"].includes(g.state) && (
                  <button
                    disabled={disabled || pending}
                    onClick={() =>
                      void act(async (fresh, review) => {
                        const result = await api.revokeScheduledApplication({
                          ...review,
                          grant_id: g.id,
                          expected_revision: g.revision,
                        });
                        if (!fresh()) return;
                        setNotice(
                          result
                            ? "Scheduled grant revoked. An in-flight effect may still finish."
                            : "Revocation cancelled.",
                        );
                        if (result) await load(fresh);
                      })
                    }
                  >
                    Revoke scheduled application {g.id}
                  </button>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
