import { useEffect, useRef, useState } from "react";
import type {
  JobReadinessSnapshot,
  SupervisedPortalRunSnapshot,
} from "@job-apply-pro/contracts";
import type {
  FinalSubmissionPreview,
  FinalSubmissionResult,
  FinalSubmissionReviewInput,
} from "../../../../../packages/contracts/src/final-submission.js";

export function FinalSubmissionPanel({
  snapshot,
  disabled,
}: {
  snapshot: JobReadinessSnapshot;
  disabled: boolean;
}) {
  const api = window.jobApplyPro.workbench;
  const scope = JSON.stringify([
    snapshot.application_id,
    snapshot.profile_id,
    snapshot.workflow_id,
    snapshot.status,
    snapshot.source_fingerprint,
    snapshot.selection_review,
    disabled,
  ]);
  const generation = useRef({ scope, id: 0 });
  if (generation.current.scope !== scope)
    generation.current = { scope, id: generation.current.id + 1 };
  const mounted = useRef(true),
    locked = useRef(false),
    active = useRef<FinalSubmissionReviewInput | null>(null);
  const [pending, setPending] = useState(false),
    [error, setError] = useState<string | null>(null),
    [notice, setNotice] = useState<string | null>(null);
  const [runs, setRuns] = useState<SupervisedPortalRunSnapshot[]>([]),
    [runId, setRunId] = useState("");
  const [preview, setPreview] = useState<{
    scope: string;
    value: FinalSubmissionPreview;
  } | null>(null);
  const [receipts, setReceipts] = useState<FinalSubmissionResult[]>([]);
  const selected = {
    application_id: snapshot.application_id,
    profile_id: snapshot.profile_id,
  };
  const current = preview?.scope === scope ? preview.value : null;
  function cancel() {
    const old = active.current;
    active.current = null;
    if (old) void api.cancelFinalSubmissionReview(old).catch(() => {});
  }
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    setRuns([]);
    setRunId("");
    setPreview(null);
    setReceipts([]);
    setError(null);
    setNotice(null);
    setPending(false);
    locked.current = false;
    return () => {
      const old = active.current;
      active.current = null;
      if (old) void api.cancelFinalSubmissionReview(old).catch(() => {});
    };
  }, [scope, api]);
  async function act(
    work: (
      fresh: () => boolean,
      review: FinalSubmissionReviewInput,
    ) => Promise<void>,
  ) {
    if (disabled || locked.current) return;
    locked.current = true;
    const epoch = generation.current.id;
    const review = {
      ...selected,
      run_id: runId,
      review_id: crypto.randomUUID(),
    };
    active.current = review;
    setPending(true);
    setError(null);
    setNotice(null);
    const fresh = () =>
      mounted.current &&
      generation.current.id === epoch &&
      active.current?.review_id === review.review_id;
    try {
      await work(fresh, review);
    } catch {
      if (fresh())
        setError(
          "Final submission needs attention. Refresh recorded receipts before proceeding. An outcome may be uncertain; nothing is retried automatically.",
        );
    } finally {
      if (fresh()) {
        active.current = null;
        locked.current = false;
        setPending(false);
      }
    }
  }
  return (
    <section aria-label="Final application review">
      <h3>Final application review</h3>
      <p>
        Application authority and schedules never approve final submission.
        Review every answer and the exact destination separately. An uncertain
        submission is never retried.
      </p>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      <button
        type="button"
        disabled={disabled || pending}
        onClick={() =>
          void act(async (fresh) => {
            const [allRuns, saved] = await Promise.all([
              api.listSupervisedPortalRuns(),
              api.listFinalSubmissions(selected),
            ]);
            if (!fresh()) return;
            if (saved.some((r) => r.application_id !== snapshot.application_id))
              throw new Error("Receipt scope changed.");
            setReceipts(saved);
            setPreview(null);
            const choices = allRuns.filter(
              (r) =>
                r.workflow_id === snapshot.workflow_id &&
                ![
                  "STOPPED",
                  "SUBMISSION_CONFIRMED",
                  "SUBMISSION_UNCERTAIN",
                ].includes(r.state),
            );
            setRuns(choices);
            setRunId(choices.length === 1 ? choices[0]!.id : "");
          })
        }
      >
        Refresh final review
      </button>
      <label>
        Final application browser run
        <select
          aria-label="Final application browser run"
          value={runId}
          disabled={disabled || pending || receipts.length > 0}
          onChange={(e) => {
            setRunId(e.target.value);
            setPreview(null);
          }}
        >
          <option value="">Select a run</option>
          {runs.map((r) => (
            <option key={r.id} value={r.id}>
              {r.portal}: {r.current_url}
            </option>
          ))}
        </select>
      </label>
      <button
        type="button"
        disabled={
          disabled ||
          pending ||
          !runId ||
          receipts.length > 0 ||
          snapshot.status !== "READY"
        }
        onClick={() =>
          void act(async (fresh, review) => {
            const p = await api.previewFinalSubmissionReviewed(review);
            if (!fresh()) return;
            if (
              p.context.application_id !== snapshot.application_id ||
              p.context.profile_id !== snapshot.profile_id ||
              p.context.run_id !== runId
            )
              throw new Error("Final review scope changed.");
            setPreview({ scope, value: p });
          })
        }
      >
        Inspect exact final application
      </button>
      {current && (
        <article aria-label="Exact final application summary">
          <p>
            {current.identity.title} at {current.identity.employer}, job{" "}
            {current.identity.external_id}
          </p>
          <p>
            Destination: {current.context.origin}. Browser profile:{" "}
            {current.context.profile_name}
          </p>
          <p>
            Account fingerprint: {current.context.account_context_fingerprint}
          </p>
          <p>
            Document: {current.document_name}, SHA-256{" "}
            {current.context.document_sha256}
          </p>
          {current.answers.map((a) => (
            <p key={a.answer_id}>
              {a.question}: {a.value}
            </p>
          ))}
          <details>
            <summary>Full visible application summary</summary>
            <p style={{ whiteSpace: "pre-wrap" }}>{current.summary_text}</p>
          </details>
          <button
            type="button"
            disabled={disabled || pending || receipts.length > 0}
            onClick={() =>
              void act(async (fresh, review) => {
                const response = await api.submitFinalApplicationReviewed({
                  ...review,
                  expected_review_fingerprint: current.review_fingerprint,
                });
                if (!fresh()) return;
                if (!response) {
                  setNotice("Final submission cancelled.");
                  return;
                }
                if (response.application_id !== snapshot.application_id)
                  throw new Error("Final receipt changed.");
                setReceipts([response]);
                setPreview(null);
                setNotice(response.notice);
              })
            }
          >
            Review and submit exact application
          </button>
        </article>
      )}
      {pending && (
        <button
          type="button"
          onClick={() => {
            cancel();
            generation.current.id++;
            locked.current = false;
            setPending(false);
            setPreview(null);
            setNotice(
              "Review dismissed. Refresh receipts if submission was already started.",
            );
          }}
        >
          Dismiss final review
        </button>
      )}
      {receipts.map((r) => (
        <article key={r.receipt_id} aria-label="Final submission receipt">
          <p>
            {r.status}: {r.notice}
          </p>
          {r.status !== "CONFIRMED" && (
            <button
              type="button"
              disabled={disabled || pending}
              onClick={() =>
                void act(async (fresh) => {
                  const value = await api.reconcileFinalSubmission({
                    ...selected,
                    receipt_id: r.receipt_id,
                  });
                  if (!fresh()) return;
                  if (
                    value.application_id !== snapshot.application_id ||
                    value.receipt_id !== r.receipt_id
                  )
                    throw new Error("Receipt changed.");
                  setReceipts((rows) =>
                    rows.map((row) =>
                      row.receipt_id === r.receipt_id ? value : row,
                    ),
                  );
                })
              }
            >
              Check exact receipt without resubmitting
            </button>
          )}
        </article>
      ))}
    </section>
  );
}
