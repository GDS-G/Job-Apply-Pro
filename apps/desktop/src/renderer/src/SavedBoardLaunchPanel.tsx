import { useEffect, useRef, useState } from "react";
import type {
  BoardApplicationReview,
  JobReadinessSnapshot,
  SupervisedPortalRunSnapshot,
} from "@job-apply-pro/contracts";
export function SavedBoardLaunchPanel({
  snapshot,
  disabled,
  onPortalStarted,
}: {
  snapshot: JobReadinessSnapshot;
  disabled: boolean;
  onPortalStarted?: (run: SupervisedPortalRunSnapshot) => void | Promise<void>;
}) {
  const scope = JSON.stringify([snapshot, disabled]);
  const generation = useRef({ scope, id: 0 });
  if (generation.current.scope !== scope)
    generation.current = { scope, id: generation.current.id + 1 };
  const request = useRef<BoardApplicationReview | null>(null),
    mounted = useRef(true);
  const [pending, setPending] = useState(false),
    [notice, setNotice] = useState("");
  function cancel() {
    if (request.current)
      void window.jobApplyPro.workbench
        .cancelSavedBoardLaunchReview(request.current)
        .catch(() => {});
  }
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      cancel();
    };
  }, []);
  useEffect(() => {
    cancel();
    request.current = null;
    setPending(false);
    setNotice("");
  }, [scope]);
  const available =
    !disabled && snapshot.status === "READY" && snapshot.supported;
  async function launch() {
    if (!available || request.current) return;
    const id = generation.current.id;
    const input = {
      application_id: snapshot.application_id,
      profile_id: snapshot.profile_id,
      review_id: crypto.randomUUID(),
    };
    request.current = input;
    setPending(true);
    setNotice("");
    const fresh = () => mounted.current && generation.current.id === id;
    try {
      const result =
        await window.jobApplyPro.workbench.reviewSavedBoardLaunch(input);
      if (!fresh() || !result) return;
      if (
        result.application_id !== input.application_id ||
        result.profile_id !== input.profile_id ||
        result.run.workflow_id !== snapshot.workflow_id
      )
        throw new Error("Run changed");
      setNotice(
        result.phase === "OPEN"
          ? "The saved job is open in its application workflow. Review again to start the exact application form."
          : "The same-job application form is ready for reviewed fields and documents. It has not been submitted.",
      );
      await onPortalStarted?.(result.run);
    } catch {
      if (fresh())
        setNotice(
          "Launch unconfirmed. Refresh current readiness and inspect browser runs before another review; no automatic retry was made.",
        );
    } finally {
      if (fresh()) {
        request.current = null;
        setPending(false);
      }
    }
  }
  return (
    <section
      aria-label="Saved board application launch"
      className="answer-entry"
    >
      <h3>Open the reviewed board application</h3>
      <p>
        Uses the saved job, current eligibility and resume reviews, and the
        existing captured browser profile. The native dialog rechecks the exact
        candidate and account. One-click submission requires separate final
        review.
      </p>
      <button
        type="button"
        disabled={!available || pending}
        onClick={() => void launch()}
      >
        Review saved-board launch
      </button>
      {pending && (
        <button type="button" onClick={cancel}>
          Cancel launch review
        </button>
      )}
      {notice && <p role="status">{notice}</p>}
    </section>
  );
}
