import { useEffect, useRef, useState } from "react";
import type {
  RecurringPreparationCommand,
  RecurringPreparationView,
  RecurringSearchOccurrence,
} from "@job-apply-pro/contracts";

export function RecurringPreparationPanel({
  profileId,
  occurrences,
  onSelectWorkflow,
}: {
  profileId: string;
  occurrences: RecurringSearchOccurrence[];
  onSelectWorkflow?: ((workflowId: string) => void) | undefined;
}) {
  const [rows, setRows] = useState<RecurringPreparationView[]>([]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const scope = useRef({ profileId, generation: 0 }),
    pending = useRef(false);
  if (scope.current.profileId !== profileId)
    scope.current = { profileId, generation: scope.current.generation + 1 };
  useEffect(() => {
    pending.current = false;
    setRows([]);
    setBusy(false);
    setError("");
    return () => {
      scope.current.generation++;
    };
  }, [profileId]);
  async function perform(command?: RecurringPreparationCommand) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    const generation = scope.current.generation;
    try {
      const api = window.jobApplyPro.workbench;
      const next = command
        ? [await api.prepareRecurringListing(profileId, command)]
        : await api.listRecurringPreparations(profileId);
      if (scope.current.generation !== generation) return;
      if (
        next.some(
          (r) =>
            r.preparation.profile_id !== profileId ||
            r.preparation.applications_created !== 0 ||
            r.preparation.state !== "NEEDS_FULL_POSTING" ||
            (command &&
              r.preparation.listing.canonical_identity !==
                command.canonical_identity),
        )
      )
        throw new Error("Mismatched preparation");
      setRows((prior) =>
        command
          ? [
              ...next,
              ...prior.filter(
                (r) => r.preparation.id !== next[0]!.preparation.id,
              ),
            ]
          : next,
      );
    } catch {
      if (scope.current.generation === generation)
        setError(
          "Local preparation could not be confirmed. Reload prepared jobs before retrying; no automatic retry was made.",
        );
    } finally {
      if (scope.current.generation === generation) {
        pending.current = false;
        setBusy(false);
      }
    }
  }
  return (
    <section aria-label="Prepared recurring jobs">
      <h4>Prepare search matches locally</h4>
      <p>
        Choose an eligible result to retain its exact search evidence. This
        creates a local shortlist record only. Full posting capture and review
        are still required. No application or browser is opened.
      </p>
      <button type="button" disabled={busy} onClick={() => void perform()}>
        Reload prepared jobs
      </button>
      <p>
        Shows up to 100 saved local records. Existing records preserve their
        first capture when the same job appears again.
      </p>
      {error && <p role="alert">{error}</p>}
      {occurrences
        .filter((o) => o.profile_id === profileId && o.state === "COMPLETED")
        .map((o) => (
          <div key={o.id}>
            {o.listings
              .filter(
                (l) =>
                  l.assessment.eligible &&
                  l.assessment.outcome === "MATCH" &&
                  ["NEW_ELIGIBLE", "DUPLICATE"].includes(l.disposition),
              )
              .map((l) => (
                <button
                  key={l.canonical_identity}
                  type="button"
                  disabled={busy || !o.page_fingerprint}
                  onClick={() =>
                    void perform({
                      occurrence_id: o.id,
                      canonical_identity: l.canonical_identity,
                      expected_page_fingerprint: o.page_fingerprint!,
                    })
                  }
                >
                  Prepare locally: {l.evidence.title ?? "Unknown title"} (
                  {o.occurrence.local_date})
                </button>
              ))}
          </div>
        ))}
      <ul>
        {rows.map(
          ({ preparation: p, reviewed_workflow_id: workflow, notice }) => (
            <li key={p.id}>
              <strong>
                {p.listing.evidence.title ?? "Unknown title"} at{" "}
                {p.listing.evidence.employer ?? "Unknown employer"}
              </strong>
              <p>Needs full posting. {notice}</p>
              <p>{p.listing.evidence.canonical_url}</p>
              <p>
                Source occurrence: {p.occurrence_id}. Saved {p.created_at}.
              </p>
              {workflow && onSelectWorkflow ? (
                <button
                  type="button"
                  onClick={() => onSelectWorkflow(workflow)}
                >
                  Open local full-posting workspace
                </button>
              ) : (
                <p>
                  Capture this exact URL in a supervised board session, inspect
                  the current board stage, then choose “Review &amp; save board
                  job locally”. Reload prepared jobs after import.{" "}
                  <a href="#supervised-posting-review">
                    Go to supervised posting review
                  </a>
                </p>
              )}
            </li>
          ),
        )}
      </ul>
    </section>
  );
}
