import { useEffect, useRef, useState } from "react";
import { runtimeProviders } from "@job-apply-pro/contracts";
import type {
  RuntimeCapabilities,
  RuntimeCapabilityState,
} from "@job-apply-pro/contracts";

export function RuntimeCapabilityPanel() {
  const [state, setState] = useState<RuntimeCapabilityState | null>(null);
  const [draft, setDraft] = useState<RuntimeCapabilities | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const live = useRef(true);
  async function reload() {
    try {
      const next = await window.jobApplyPro.workbench.getRuntimeCapabilities();
      if (live.current) {
        setState(next);
        setDraft(next.saved.capabilities);
        setError(null);
      }
    } catch {
      if (live.current)
        setError(
          "Runtime settings could not be loaded. No capabilities were changed.",
        );
    }
  }
  useEffect(() => {
    live.current = true;
    void reload();
    return () => {
      live.current = false;
      void window.jobApplyPro.workbench.cancelRuntimeCapabilityReview();
    };
  }, []);
  async function save() {
    if (!state || !draft || pending) return;
    setPending(true);
    setError(null);
    try {
      const next =
        await window.jobApplyPro.workbench.saveRuntimeCapabilitiesReviewed({
          expected_revision: state.saved.revision,
          capabilities: draft,
        });
      if (next && live.current) {
        setState(next);
        setDraft(next.saved.capabilities);
      }
    } catch {
      if (live.current)
        setError(
          "Settings were not confirmed. Reload and review again before saving.",
        );
    } finally {
      if (live.current) setPending(false);
    }
  }
  return (
    <section
      className="panel"
      id="runtime-capability-settings"
      tabIndex={-1}
      aria-label="Browser capability settings"
    >
      <div className="panel__header">
        <div>
          <h2>Browser capability settings</h2>
          <p>
            Capabilities apply only after closing and reopening the app.
            Existing account and application reviews remain required.
          </p>
        </div>
      </div>
      {state && (
        <p>
          Active now: browser runs{" "}
          {state.active.browser_enabled ? "enabled" : "disabled"}; reviewed form
          actions{" "}
          {state.active.field_execution_enabled ? "enabled" : "disabled"};
          final-submission review{" "}
          {state.active.submission_review_enabled ? "enabled" : "disabled"}.
        </p>
      )}
      {state?.restart_required && (
        <p role="status">
          Saved settings differ from this running session. Pause current runs if
          needed, then close and reopen the app normally. Nothing running has
          been stopped or restarted.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {draft && (
        <fieldset disabled={pending}>
          <legend>Next app start</legend>
          <label>
            <input
              type="checkbox"
              checked={draft.browser_enabled}
              onChange={(e) =>
                setDraft(
                  e.target.checked
                    ? { ...draft, browser_enabled: true }
                    : {
                        browser_enabled: false,
                        field_execution_enabled: false,
                        submission_review_enabled: false,
                        providers: [],
                      },
                )
              }
            />{" "}
            Enable reviewed browser and search runs
          </label>
          <fieldset disabled={!draft.browser_enabled}>
            <legend>Allowed providers</legend>
            {runtimeProviders.map((provider) => (
              <label key={provider}>
                <input
                  type="checkbox"
                  checked={draft.providers.includes(provider)}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      providers: e.target.checked
                        ? [...draft.providers, provider]
                        : draft.providers.filter((p) => p !== provider),
                    })
                  }
                />
                {provider.replaceAll("_", " ")}
              </label>
            ))}
          </fieldset>
          <label>
            <input
              type="checkbox"
              disabled={!draft.browser_enabled}
              checked={draft.field_execution_enabled}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  field_execution_enabled: e.target.checked,
                  submission_review_enabled:
                    e.target.checked && draft.submission_review_enabled,
                })
              }
            />{" "}
            Enable reviewed fields, resume uploads and non-final Next
          </label>
          <label>
            <input
              type="checkbox"
              disabled={!draft.field_execution_enabled}
              checked={draft.submission_review_enabled}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  submission_review_enabled: e.target.checked,
                })
              }
            />{" "}
            Enable the separate final-submission review
          </label>
          <p>
            This does not authorize sending any application. Final submission
            needs its own exact review. Unknown questions, login, challenges,
            legal controls and uncertain outcomes still need attention.
          </p>
          <button
            type="button"
            disabled={
              pending || (draft.browser_enabled && !draft.providers.length)
            }
            onClick={() => void save()}
          >
            Review settings for next start
          </button>
        </fieldset>
      )}
      <button type="button" disabled={pending} onClick={() => void reload()}>
        Reload runtime settings
      </button>
      {pending && (
        <button
          type="button"
          onClick={() =>
            void window.jobApplyPro.workbench.cancelRuntimeCapabilityReview()
          }
        >
          Cancel settings review
        </button>
      )}
    </section>
  );
}
