import { useEffect, useRef, useState } from "react";
import type {
  ApplicationAnswer,
  ApplicationAuthorization,
  ApplicationAuthorityReview,
  ApplicationRunReport,
  ApplicationStepReceipt,
  EmployerDestinationBinding,
  JobReadinessSnapshot,
  SupervisedPortalRunSnapshot,
} from "@job-apply-pro/contracts";

export function ApplicationAuthorityPanel({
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
    active = useRef<ApplicationAuthorityReview | null>(null),
    locked = useRef(false);
  const [pending, setPending] = useState(false),
    [error, setError] = useState<string | null>(null),
    [notice, setNotice] = useState<string | null>(null);
  const [loaded, setLoaded] = useState<{
    scope: string;
    grants: ApplicationAuthorization[];
    runs: SupervisedPortalRunSnapshot[];
    answers: ApplicationAnswer[];
    bindings: EmployerDestinationBinding[];
  } | null>(null);
  const [runId, setRunId] = useState(""),
    [bindingId, setBindingId] = useState(""),
    [answerIds, setAnswerIds] = useState<string[]>([]);
  const [maxSteps, setMaxSteps] = useState(40),
    [maxNavigation, setMaxNavigation] = useState(0),
    [maxSeconds, setMaxSeconds] = useState(600),
    [minutes, setMinutes] = useState(60);
  const [report, setReport] = useState<ApplicationRunReport | null>(null),
    [receipts, setReceipts] = useState<ApplicationStepReceipt[] | null>(null);
  const data = loaded?.scope === scope ? loaded : null;
  const selectedScope = {
    application_id: snapshot.application_id,
    profile_id: snapshot.profile_id,
  };
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    setLoaded(null);
    setRunId("");
    setBindingId("");
    setAnswerIds([]);
    setError(null);
    setNotice(null);
    setReport(null);
    setReceipts(null);
    setPending(false);
    locked.current = false;
    return () => {
      const previous = active.current;
      active.current = null;
      if (previous)
        void api.cancelApplicationAuthorityReview(previous).catch(() => {});
    };
  }, [scope, api]);
  async function action(
    work: (
      fresh: () => boolean,
      review: ApplicationAuthorityReview,
    ) => Promise<void>,
  ) {
    if (disabled || locked.current) return;
    locked.current = true;
    const token = generation.current.id,
      review = { ...selectedScope, review_id: crypto.randomUUID() };
    active.current = review;
    setPending(true);
    setError(null);
    setNotice(null);
    setReport(null);
    setReceipts(null);
    const fresh = () => mounted.current && generation.current.id === token;
    try {
      await work(fresh, review);
    } catch {
      if (fresh())
        setError(
          "Application authority needs attention. Refresh the current state before retrying. An action may already have started; nothing is retried automatically.",
        );
    } finally {
      if (active.current?.review_id === review.review_id) active.current = null;
      if (fresh()) {
        locked.current = false;
        setPending(false);
      }
    }
  }
  async function load(fresh: () => boolean) {
    const [grants, runs, answers, employer] = await Promise.all([
      api.listApplicationAuthorities(selectedScope),
      api.listSupervisedPortalRuns(),
      api.listApplicationAnswers(snapshot.application_id),
      api.getEmployerHandoffState(snapshot.application_id, snapshot.profile_id),
    ]);
    if (!fresh()) return;
    if (
      grants.some(
        (g) =>
          g.context.application_id !== snapshot.application_id ||
          g.context.profile_id !== snapshot.profile_id ||
          g.context.workflow_id !== snapshot.workflow_id,
      ) ||
      answers.some(
        (a) =>
          a.application_id !== snapshot.application_id ||
          a.profile_id !== snapshot.profile_id ||
          a.job_id !== snapshot.job_id,
      ) ||
      employer.application_id !== snapshot.application_id ||
      employer.read_only !== true ||
      employer.bindings.some(
        (b) =>
          b.context.application_id !== snapshot.application_id ||
          b.context.profile_id !== snapshot.profile_id,
      )
    )
      throw new Error("Returned application scope changed.");
    setLoaded({
      scope,
      grants,
      runs: runs.filter(
        (r) =>
          r.workflow_id === snapshot.workflow_id &&
          !["STOPPED", "SUBMISSION_CONFIRMED", "SUBMISSION_UNCERTAIN"].includes(
            r.state,
          ),
      ),
      answers: answers.filter(
        (a) =>
          ["REVIEWED", "PROMOTED"].includes(a.status) &&
          ["APPLICATIONS", "ANY"].includes(a.reuse_permission) &&
          a.answer?.trim(),
      ),
      bindings: employer.bindings.filter(
        (b) =>
          b.status === "ACTIVE" &&
          b.context.workflow_id === snapshot.workflow_id,
      ),
    });
  }
  const bindings = data?.bindings.filter((b) => b.run_id === runId) ?? [];
  const binding = bindings.find((b) => b.id === bindingId);
  const canApprove =
    !!data &&
    snapshot.status === "READY" &&
    data.runs.some((r) => r.id === runId) &&
    answerIds.length > 0 &&
    answerIds.every((id) => data.answers.some((a) => a.id === id)) &&
    (!bindingId || !!binding) &&
    [
      [maxSteps, 1, 100],
      [maxNavigation, 0, 20],
      [maxSeconds, 1, 3600],
      [minutes, 1, 10080],
    ].every(
      ([v, min, max]) => Number.isSafeInteger(v) && v! >= min! && v! <= max!,
    );
  return (
    <section
      className="answer-entry"
      aria-label="Bounded application authority"
    >
      <h3>Authorize one reviewed application</h3>
      <p>
        Fill exact approved answers, attach the pinned resume and advance
        supported non-final steps within the selected limits. Final submission
        always needs separate review.
      </p>
      <p>
        Changed URL, account, source, resume, answers or employer binding puts
        the run on hold. Unknown questions, login, challenges, legal controls,
        new claims, secret or critically sensitive data and uncertain outcomes
        need review.
      </p>
      <button
        type="button"
        disabled={disabled || pending}
        onClick={() => void action(load)}
      >
        Refresh application authority
      </button>
      {pending && <p role="status">Reviewing application authority...</p>}
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {data && (
        <>
          <p>
            Selected immutable resume:{" "}
            {snapshot.selection_review?.document_version_id ??
              "Review a resume first"}
          </p>
          <label>
            Application browser run
            <select
              value={runId}
              disabled={disabled || pending}
              onChange={(e) => {
                setRunId(e.target.value);
                setBindingId("");
              }}
            >
              <option value="">Choose the exact application run</option>
              {data.runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.portal}: {r.id} ({r.allowed_origins.join(", ")})
                </option>
              ))}
            </select>
          </label>
          <label>
            Existing employer job binding
            <select
              value={bindingId}
              disabled={disabled || pending}
              onChange={(e) => setBindingId(e.target.value)}
            >
              <option value="">
                Use the saved source job, not a private destination
              </option>
              {bindings.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.identity.title} at {b.identity.employer}, revision{" "}
                  {b.revision} ({b.destination_origin})
                </option>
              ))}
            </select>
          </label>
          <p>
            For a private employer page, review and approve its exact job
            binding in Employer application handoff first.
          </p>
          <fieldset disabled={disabled || pending}>
            <legend>Approved application answers to pin</legend>
            {data.answers.length === 0 && (
              <p>
                No approved answers are available. Review this application's
                answers first.
              </p>
            )}
            {data.answers.map((a) => (
              <label key={a.id}>
                <input
                  type="checkbox"
                  checked={answerIds.includes(a.id)}
                  onChange={(e) =>
                    setAnswerIds((ids) =>
                      e.target.checked
                        ? [...ids, a.id]
                        : ids.filter((id) => id !== a.id),
                    )
                  }
                />
                {a.canonical_field}, revision {a.revision}: {a.question}
                <span> Approved answer: {a.answer}</span>
              </label>
            ))}
          </fieldset>
          <fieldset disabled={disabled || pending}>
            <legend>Authority limits</legend>
            <label>
              Maximum steps
              <input
                type="number"
                min={1}
                max={100}
                value={maxSteps}
                onChange={(e) => setMaxSteps(e.target.valueAsNumber)}
              />
            </label>
            <label>
              Maximum navigation steps
              <input
                type="number"
                min={0}
                max={20}
                value={maxNavigation}
                onChange={(e) => setMaxNavigation(e.target.valueAsNumber)}
              />
            </label>
            <label>
              Maximum runtime seconds
              <input
                type="number"
                min={1}
                max={3600}
                value={maxSeconds}
                onChange={(e) => setMaxSeconds(e.target.valueAsNumber)}
              />
            </label>
            <label>
              Expires in minutes
              <input
                type="number"
                min={1}
                max={10080}
                value={minutes}
                onChange={(e) => setMinutes(e.target.valueAsNumber)}
              />
            </label>
          </fieldset>
          <button
            type="button"
            disabled={disabled || pending || !canApprove}
            onClick={() =>
              void action(async (fresh, review) => {
                const result = await api.approveApplicationAuthorityReviewed({
                  ...review,
                  run_id: runId,
                  answer_ids: answerIds,
                  destination_binding_id: binding?.id ?? null,
                  destination_binding_revision: binding?.revision ?? null,
                  max_steps: maxSteps,
                  max_navigation_steps: maxNavigation,
                  max_run_seconds: maxSeconds,
                  expires_in_minutes: minutes,
                });
                if (!fresh()) return;
                if (!result) {
                  setNotice("Application authorization cancelled.");
                  return;
                }
                if (
                  result.context.application_id !== snapshot.application_id ||
                  result.context.profile_id !== snapshot.profile_id ||
                  result.context.workflow_id !== snapshot.workflow_id ||
                  result.context.run_id !== runId ||
                  result.status !== "ACTIVE" ||
                  result.request.final_submission !== "SEPARATE_REVIEW_REQUIRED"
                )
                  throw new Error("Authority scope changed.");
                await load(fresh);
                if (fresh())
                  setNotice(
                    "Authority saved. Choose Run reviewed answers when ready. No browser action has been started.",
                  );
              })
            }
          >
            Review and authorize this application
          </button>
          {data.grants.map((g) => (
            <article key={g.id} aria-label={`Application authority ${g.id}`}>
              <p>
                {g.status}: {g.context.origin}, run {g.context.run_id}. Expires{" "}
                {g.request.expires_at}. Maximum {g.request.max_steps} steps,{" "}
                {g.request.max_navigation_steps} navigation steps,{" "}
                {g.request.max_run_seconds} seconds.
              </p>
              <p>
                Pinned resume {g.context.document_version_id}. Fields:{" "}
                {g.context.answers
                  .map((a) => `${a.canonical_field} (revision ${a.revision})`)
                  .join(", ")}
                . Final submission not authorized.
              </p>
              <button
                type="button"
                disabled={
                  disabled ||
                  pending ||
                  g.status !== "ACTIVE" ||
                  snapshot.status !== "READY" ||
                  Date.parse(g.request.expires_at) <= Date.now()
                }
                onClick={() =>
                  void action(async (fresh, review) => {
                    const result = await api.runApplicationAuthorityReviewed({
                      ...review,
                      authorization_id: g.id,
                      expected_revision: g.revision,
                    });
                    if (!fresh()) return;
                    if (!result) {
                      setNotice("Application run cancelled.");
                      return;
                    }
                    if (
                      result.authorization_id !== g.id ||
                      result.submitted !== false
                    )
                      throw new Error("Run result scope changed.");
                    await load(fresh);
                    if (fresh()) setReport(result);
                  })
                }
              >
                Run reviewed answers
              </button>
              <button
                type="button"
                disabled={disabled || pending || g.status !== "ACTIVE"}
                onClick={() =>
                  void action(async (fresh, review) => {
                    const result = await api.revokeApplicationAuthorityReviewed(
                      {
                        ...review,
                        authorization_id: g.id,
                        expected_revision: g.revision,
                      },
                    );
                    if (!fresh()) return;
                    if (!result) {
                      setNotice("Authority revocation cancelled.");
                      return;
                    }
                    if (
                      result.id !== g.id ||
                      result.status !== "REVOKED" ||
                      result.context.application_id !==
                        snapshot.application_id ||
                      result.context.profile_id !== snapshot.profile_id
                    )
                      throw new Error("Revocation scope changed.");
                    await load(fresh);
                    if (fresh())
                      setNotice(
                        "Authority revoked. Earlier actions are not undone.",
                      );
                  })
                }
              >
                Revoke application authority
              </button>
              <button
                type="button"
                disabled={disabled || pending}
                onClick={() =>
                  void action(async (fresh) => {
                    const result = await api.listApplicationAuthoritySteps({
                      ...selectedScope,
                      authorization_id: g.id,
                    });
                    if (!fresh()) return;
                    if (result.some((r) => r.authorization_id !== g.id))
                      throw new Error("Receipt scope changed.");
                    setReceipts(result);
                  })
                }
              >
                Review recorded steps
              </button>
            </article>
          ))}
        </>
      )}
      {report && (
        <p role="status">
          {report.status}: {report.reason}. Verified steps:{" "}
          {report.verified_steps}. Application not submitted.
        </p>
      )}
      {receipts && (
        <div aria-label="Application step receipts">
          {receipts.length === 0 ? (
            <p>No recorded steps.</p>
          ) : (
            receipts.map((r) => (
              <p key={r.id}>
                Step {r.sequence}: {r.plan.action}, {r.state}. Receipt {r.id}.
              </p>
            ))
          )}
        </div>
      )}
    </section>
  );
}
