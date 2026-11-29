import { useEffect, useRef, useState } from "react";
import type {
  ScheduledStepPollingStatus,
  ScheduledStepGrant,
  ScheduledStepReport,
} from "@job-apply-pro/contracts";
export function ScheduledStepPanel({
  profileId,
  onCaptureRequired,
}: {
  profileId: string;
  onCaptureRequired: (runId: string) => void;
}) {
  const scope = useRef({ profileId, revision: 0 });
  if (scope.current.profileId !== profileId)
    scope.current = { profileId, revision: scope.current.revision + 1 };
  const mounted = useRef(true),
    pending = useRef<number | null>(null);
  const [data, setData] = useState<{
    profileId: string;
    grants: ScheduledStepGrant[];
    polling: ScheduledStepPollingStatus;
    reports: ScheduledStepReport[];
  } | null>(null);
  const [uncertain, setUncertain] = useState<string[]>([]);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  async function load(revision = scope.current.revision) {
    const [grants, reports, polling] = await Promise.all([
      window.jobApplyPro.workbench.listScheduledStepGrants(profileId),
      window.jobApplyPro.workbench.listScheduledStepReports(profileId),
      window.jobApplyPro.workbench.getScheduledStepPolling(),
    ]);
    if (!mounted.current || scope.current.revision !== revision) return;
    if (grants.some((g) => g.request.profile_id !== profileId))
      throw new Error("Mismatched profile");
    if (
      polling.requires_open_app !== true ||
      polling.final_submission_supported !== false
    )
      throw new Error("Invalid polling status");
    setData({ profileId, grants, reports, polling });
  }
  useEffect(() => {
    pending.current = null;
    setBusy(false);
    setData(null);
    setError("");
    const revision = scope.current.revision;
    void load(revision).catch(() => {
      if (mounted.current && scope.current.revision === revision)
        setError(
          "Could not load scheduled grants. Refresh before taking action.",
        );
    });
  }, [profileId]);
  async function operate(
    kind: "refresh" | "revoke" | "run" | "poll",
    grant?: ScheduledStepGrant,
  ) {
    const revision = scope.current.revision;
    if (pending.current === revision) return;
    pending.current = revision;
    setBusy(true);
    setError("");
    try {
      if (kind === "poll" && data?.profileId === profileId) {
        const status =
          await window.jobApplyPro.workbench.setScheduledStepPolling(
            !data.polling.enabled,
            data.polling.revision,
          );
        if (!mounted.current || scope.current.revision !== revision) return;
        if (status === null) return;
        if (status.enabled)
          for (const item of data.grants.filter((item) => !item.revoked))
            onCaptureRequired(item.request.approval.run_id);
      }
      if (grant && kind !== "refresh") {
        const result =
          kind === "revoke"
            ? await window.jobApplyPro.workbench.revokeScheduledStepGrant(
                profileId,
                grant.request.id,
                grant.revision,
              )
            : await window.jobApplyPro.workbench.runScheduledStepDue(
                profileId,
                grant.request.id,
                grant.revision,
              );
        if (result && kind === "run")
          onCaptureRequired(grant.request.approval.run_id);
        if (!mounted.current || scope.current.revision !== revision) return;
        if (result === null) return;
      }
      await load(revision);
    } catch {
      if (grant && kind === "run") {
        setUncertain((current) => [...new Set([...current, grant.request.id])]);
        onCaptureRequired(grant.request.approval.run_id);
      }
      if (mounted.current && scope.current.revision === revision)
        setError(
          "Operation could not be confirmed. Refresh grants and reports; do not repeat an uncertain step.",
        );
    } finally {
      if (mounted.current && scope.current.revision === revision) {
        pending.current = null;
        setBusy(false);
      }
    }
  }
  const current = data?.profileId === profileId ? data : null;
  return (
    <section aria-label="Scheduled step grants" className="answer-entry">
      <strong>Scheduled step grants</strong>
      <p>
        Authorize one exact non-final step from its existing field or Greenhouse
        action review. Saving a grant does not enable polling. A schedule
        already due today may be eligible immediately. New capture and
        authorization are required for continuation.
      </p>
      <button
        type="button"
        disabled={busy}
        onClick={() => void operate("refresh")}
      >
        Refresh scheduled grants
      </button>
      {current ? (
        <section aria-label="App-wide authorized step polling">
          <strong>
            App-wide authorized step polling:{" "}
            {current.polling.enabled ? "Enabled" : "Disabled"}
          </strong>
          <p>
            Checks existing exact grants across all profiles every 30 seconds
            while this app remains open. Resets to disabled on restart; no
            operating-system task or final submissions.
          </p>
          <p>
            Active steps: {current.polling.active_step_count}. Disabling stops
            new admissions; it cannot cancel or undo in-flight steps.
          </p>
          {!current.polling.available ? (
            <p>Polling unavailable under current execution capabilities.</p>
          ) : null}
          {current.polling.last_error ? (
            <p>
              Polling reported an error. Refresh reports and inspect current
              evidence before another action.
            </p>
          ) : null}
          <button
            type="button"
            disabled={
              busy || (!current.polling.available && !current.polling.enabled)
            }
            onClick={() => void operate("poll")}
          >
            {current.polling.enabled
              ? "Review disabling polling"
              : "Review enabling polling"}
          </button>
        </section>
      ) : null}
      {error ? <p role="alert">{error}</p> : null}
      {current?.grants.length === 0 ? <p>No scheduled step grants.</p> : null}
      {current?.grants.map((grant) => {
        const reports = current.reports.filter(
          (r) => r.grant_id === grant.request.id,
        );
        const consumed =
          uncertain.includes(grant.request.id) ||
          reports.some((r) =>
            ["ADMITTED", "VERIFIED_CAPTURE_REQUIRED", "UNCERTAIN"].includes(
              r.status,
            ),
          );
        const expired = Date.parse(grant.request.expires_at) <= Date.now();
        return (
          <article key={grant.request.id}>
            <strong>
              {grant.request.approval.action} /{" "}
              {grant.request.approval.control_key}
            </strong>
            <p>
              Application: {grant.request.approval.application_id} / Grant:{" "}
              {grant.request.id}
            </p>
            <p>
              Expires: {grant.request.expires_at} / Revision: {grant.revision} /{" "}
              {grant.revoked
                ? "Revoked"
                : expired
                  ? "Expired"
                  : consumed
                    ? "Already admitted; capture/review required"
                    : "One use available subject to due-time checks"}
            </p>
            {grant.retirement_reason ? (
              <p>
                Retirement reason:{" "}
                {grant.retirement_reason.replaceAll("_", " ")}
              </p>
            ) : null}
            <button
              type="button"
              disabled={busy || grant.revoked || expired || consumed}
              onClick={() => void operate("run", grant)}
            >
              Review & run due step
            </button>
            <button
              type="button"
              disabled={busy || grant.revoked}
              onClick={() => void operate("revoke", grant)}
            >
              Revoke scheduled grant
            </button>
            {reports.map((report, i) => (
              <p key={i}>
                {report.status} / {report.observed_at}. No final submission
                attempted or confirmed.
              </p>
            ))}
          </article>
        );
      })}
    </section>
  );
}
