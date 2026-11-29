import { useEffect, useRef, useState } from "react";
import type {
  EmployerHandoffState,
  EmployerHandoffAdmission,
  JobReadinessSnapshot,
  SupervisedPortalRunSnapshot,
} from "@job-apply-pro/contracts";

export function EmployerHandoffPanel({
  snapshot,
  disabled,
  onPortalStarted,
}: {
  snapshot: JobReadinessSnapshot;
  disabled: boolean;
  onPortalStarted?: (run: SupervisedPortalRunSnapshot) => void | Promise<void>;
}) {
  const scope = JSON.stringify([
    snapshot.application_id,
    snapshot.profile_id,
    snapshot.source_fingerprint,
    snapshot.status,
    snapshot.selection_review,
    disabled,
  ]);
  const generation = useRef({ scope, id: 0 });
  if (generation.current.scope !== scope)
    generation.current = { scope, id: generation.current.id + 1 };
  const mounted = useRef(true),
    locked = useRef<number | null>(null);
  const [pending, setPending] = useState(false),
    [error, setError] = useState<string | null>(null),
    [notice, setNotice] = useState<string | null>(null);
  const [state, setState] = useState<EmployerHandoffState | null>(null),
    [runs, setRuns] = useState<SupervisedPortalRunSnapshot[]>([]);
  const [selected, setSelected] = useState(""),
    [control, setControl] = useState("");
  const [employer, setEmployer] = useState(""),
    [title, setTitle] = useState(""),
    [jobId, setJobId] = useState("");
  const [evidence, setEvidence] = useState<
    "STRUCTURED_POSTING" | "EXPLICIT_REVIEW"
  >("EXPLICIT_REVIEW");
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    locked.current = null;
    setPending(false);
    setState(null);
    setRuns([]);
    setError(null);
    setNotice(null);
    setSelected("");
    setControl("");
    setEmployer("");
    setTitle("");
    setJobId("");
    setEvidence("EXPLICIT_REVIEW");
  }, [scope]);
  const api = window.jobApplyPro.workbench;
  const source =
    snapshot.source && "capture" in snapshot.source ? snapshot.source : null;
  const sourceRun = source
    ? runs.find(
        (r) =>
          r.id === source.capture.run_id &&
          r.workflow_id === source.capture.workflow_id &&
          r.browser_session_id === source.capture.browser_session_id &&
          r.page_fingerprint === source.capture.page_fingerprint,
      )
    : undefined;
  const links =
    sourceRun?.observed_controls.filter(
      (c) =>
        c.kind === "LINK" &&
        c.observed_target &&
        c.visible &&
        !c.disabled &&
        !c.accessibility_hidden &&
        !c.inert &&
        /^apply(?: now| on (?:company|employer)(?: website)?| for (?:this )?(?:job|position))?$/i.test(
          c.label || c.text,
        ),
    ) ?? [];
  const admission = state?.admissions.find((a) => a.id === selected);
  const target = admission?.target_session_id
    ? runs.find(
        (r) =>
          r.browser_session_id === admission.target_session_id &&
          r.workflow_id === snapshot.workflow_id,
      )
    : undefined;
  const binding = state?.bindings.find((b) => b.admission_id === selected);
  async function action(work: (fresh: () => boolean) => Promise<void>) {
    const token = generation.current.id;
    if (disabled || locked.current === token) return;
    locked.current = token;
    setPending(true);
    setError(null);
    setNotice(null);
    const fresh = () => mounted.current && generation.current.id === token;
    try {
      await work(fresh);
    } catch {
      if (fresh())
        setError(
          "Employer review needs attention. Refresh the saved state and current browser capture before retrying. Nothing is retried automatically.",
        );
    } finally {
      if (fresh()) {
        locked.current = null;
        setPending(false);
      }
    }
  }
  async function load(fresh: () => boolean) {
    const [next, nextRuns] = await Promise.all([
      api.getEmployerHandoffState(snapshot.application_id, snapshot.profile_id),
      api.listSupervisedPortalRuns(),
    ]);
    if (!fresh()) return;
    if (
      next.application_id !== snapshot.application_id ||
      next.read_only !== true ||
      next.admissions.some(
        (a) =>
          a.context.profile_id !== snapshot.profile_id ||
          a.context.application_id !== snapshot.application_id,
      ) ||
      next.bindings.some(
        (b) =>
          b.context.profile_id !== snapshot.profile_id ||
          b.context.application_id !== snapshot.application_id,
      )
    )
      throw new Error("Employer scope changed.");
    setState(next);
    setRuns(nextRuns);
  }
  function choose(value: EmployerHandoffAdmission) {
    setSelected(value.id);
    setJobId("");
    setEmployer(source?.employer ?? "");
    setTitle(source?.title ?? "");
    setEvidence("EXPLICIT_REVIEW");
    setNotice(null);
  }
  return (
    <section aria-label="Employer application handoff" className="answer-entry">
      <h3>Open and review an employer application</h3>
      <p>
        Use the saved board posting and selected resume to review its exact
        employer link. Each destination stays isolated until you bind the
        intended job. This does not submit an application.
      </p>
      <button
        type="button"
        disabled={disabled || pending}
        onClick={() => void action(load)}
      >
        Refresh employer handoff
      </button>
      {pending ? <p role="status">Reviewing employer application...</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      {notice ? <p role="status">{notice}</p> : null}
      {state && (
        <>
          {!sourceRun ? (
            <p>
              Reopen and capture the original saved board posting to prepare its
              employer link.
            </p>
          ) : null}
          {links.length > 0 ? (
            <>
              <label>
                Observed employer link
                <select
                  value={control}
                  onChange={(e) => setControl(e.target.value)}
                  disabled={disabled || pending}
                >
                  <option value="">Choose an observed application link</option>
                  {links.map((c) => (
                    <option key={c.control_key} value={c.control_key}>
                      {c.label || c.text} ({c.observed_target?.origin})
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                disabled={
                  disabled ||
                  pending ||
                  snapshot.status !== "READY" ||
                  !links.some((c) => c.control_key === control)
                }
                onClick={() =>
                  void action(async (fresh) => {
                    const result = await api.reviewAndOpenEmployer({
                      application_id: snapshot.application_id,
                      profile_id: snapshot.profile_id,
                      control_key: control,
                    });
                    if (!fresh()) return;
                    if (!result) {
                      setNotice("Employer launch cancelled.");
                      return;
                    }
                    if (
                      result.admission.context.application_id !==
                        snapshot.application_id ||
                      result.admission.context.profile_id !==
                        snapshot.profile_id ||
                      result.admission.target_session_id !==
                        result.run.browser_session_id ||
                      result.run.workflow_id !== snapshot.workflow_id
                    )
                      throw new Error("Launch scope mismatch.");
                    await load(fresh);
                    if (!fresh()) return;
                    choose(result.admission);
                    setNotice(
                      "Employer page opened. Review and bind the destination job before any form action.",
                    );
                    await onPortalStarted?.(result.run);
                  })
                }
              >
                Review and open employer destination
              </button>
            </>
          ) : sourceRun ? (
            <p>
              No exact employer application link is available in this capture.
            </p>
          ) : null}
          {state.admissions.map((a) => (
            <div key={a.id}>
              <button
                type="button"
                disabled={disabled || pending}
                onClick={() => choose(a)}
              >
                Review destination: {a.target.display_url}
              </button>
              <span> {a.state}</span>
            </div>
          ))}
          {admission ? (
            <article aria-label="Employer destination review">
              <p>Destination origin: {admission.target.origin}</p>
              <p>Launch state: {admission.state}</p>
              {binding ? (
                <p>
                  Job binding: {binding.status}, revision {binding.revision}.{" "}
                  {binding.identity.title} at {binding.identity.employer} (
                  {binding.identity.job_identifier})
                </p>
              ) : null}
              {target &&
              admission.state === "LAUNCHED" &&
              binding?.status !== "ACTIVE" ? (
                <>
                  <p>
                    Check the open employer page. Enter the exact destination
                    job identity. A manually entered identity must be checked by
                    you in the native confirmation.
                  </p>
                  <label>
                    Identity evidence
                    <select
                      value={evidence}
                      onChange={(e) =>
                        setEvidence(e.target.value as typeof evidence)
                      }
                      disabled={disabled || pending}
                    >
                      <option value="EXPLICIT_REVIEW">
                        I will verify the exact job manually
                      </option>
                      <option value="STRUCTURED_POSTING">
                        Match the observed structured job posting
                      </option>
                    </select>
                  </label>
                  <label>
                    Destination employer
                    <input
                      value={employer}
                      maxLength={200}
                      onChange={(e) => setEmployer(e.target.value)}
                      disabled={disabled || pending}
                    />
                  </label>
                  <label>
                    Destination job title
                    <input
                      value={title}
                      maxLength={200}
                      onChange={(e) => setTitle(e.target.value)}
                      disabled={disabled || pending}
                    />
                  </label>
                  <label>
                    Destination job identifier
                    <input
                      value={jobId}
                      maxLength={200}
                      onChange={(e) => setJobId(e.target.value)}
                      disabled={disabled || pending}
                    />
                  </label>
                  <button
                    type="button"
                    disabled={
                      disabled ||
                      pending ||
                      !employer.trim() ||
                      !title.trim() ||
                      !jobId.trim()
                    }
                    onClick={() =>
                      void action(async (fresh) => {
                        const result = await api.reviewAndBindEmployer({
                          application_id: snapshot.application_id,
                          profile_id: snapshot.profile_id,
                          admission_id: admission.id,
                          run_id: target.id,
                          expected_page_fingerprint: target.page_fingerprint,
                          evidence_kind: evidence,
                          employer: employer.trim(),
                          title: title.trim(),
                          job_identifier: jobId.trim(),
                        });
                        if (!fresh()) return;
                        if (!result) {
                          setNotice("Job binding cancelled.");
                          return;
                        }
                        await load(fresh);
                        if (fresh())
                          setNotice(
                            "Employer job bound. Form actions still require their exact authorization.",
                          );
                      })
                    }
                  >
                    Review and bind employer job
                  </button>
                </>
              ) : null}
              {admission.state === "LAUNCHED" && !target ? (
                <p>
                  Destination session is unavailable. A lost private browser
                  session needs a fresh reviewed admission.
                </p>
              ) : null}
              {binding && binding.status !== "REVOKED" ? (
                <button
                  type="button"
                  disabled={disabled || pending}
                  onClick={() =>
                    void action(async (fresh) => {
                      const result = await api.reviewAndRevokeEmployer({
                        application_id: snapshot.application_id,
                        profile_id: snapshot.profile_id,
                        binding_id: binding.id,
                        expected_revision: binding.revision,
                      });
                      if (!fresh()) return;
                      if (!result) {
                        setNotice("Revocation cancelled.");
                        return;
                      }
                      await load(fresh);
                      if (fresh()) setNotice("Employer binding revoked.");
                    })
                  }
                >
                  Review and revoke employer binding
                </button>
              ) : null}
            </article>
          ) : null}
        </>
      )}
    </section>
  );
}
