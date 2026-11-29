import { useEffect, useRef, useState } from "react";
import type {
  BrowserSessionSnapshot,
  SetupProvider,
} from "@job-apply-pro/contracts";
const providers: SetupProvider[] = [
  "linkedin",
  "indeed",
  "dice",
  "careerbuilder",
  "monster",
  "glassdoor",
  "ziprecruiter",
];
export function ProviderSetupPanel({
  profileId,
  onClosed,
}: {
  profileId: string;
  onClosed: () => void;
}) {
  const api = window.jobApplyPro.workbench;
  const [provider, setProvider] = useState<SetupProvider>("linkedin"),
    [sessions, setSessions] = useState<BrowserSessionSnapshot[]>([]),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const epoch = useRef(0),
    pending = useRef(false);
  useEffect(() => {
    epoch.current++;
    pending.current = false;
    setSessions([]);
    setError("");
    setBusy(false);
    return () => {
      epoch.current++;
      void api.cancelProviderSetupReview(profileId).catch(() => undefined);
    };
  }, [profileId, provider, api]);
  async function perform(
    operation: "open" | "list" | "close",
    sessionId?: string,
  ) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    const current = epoch.current;
    try {
      if (operation === "open")
        await api.reviewAndOpenProviderSetup(profileId, provider);
      if (operation === "close" && sessionId)
        await api.closeProviderSetup(profileId, sessionId);
      if (current !== epoch.current) return;
      const rows = await api.listProviderSetupSessions(profileId, provider);
      if (current === epoch.current) {
        setSessions(
          rows.filter(
            (s) => s.workflow_id === `provider-setup:${profileId}:${provider}`,
          ),
        );
        if (operation === "close") onClosed();
      }
    } catch {
      if (current === epoch.current)
        setError(
          "Provider setup could not complete. Refresh sessions and inspect the browser before retrying; no automatic retry was made.",
        );
    } finally {
      if (current === epoch.current) {
        pending.current = false;
        setBusy(false);
      }
    }
  }
  return (
    <section aria-label="Manual provider sign-in">
      <h3>First-time provider sign-in</h3>
      <p>
        Open an isolated profile and sign in yourself. Close it here when
        finished, then bind the available profile below. The app does not verify
        which account you signed in to.
      </p>
      <label>
        Sign-in provider{" "}
        <select
          aria-label="Sign-in provider"
          value={provider}
          disabled={busy}
          onChange={(e) => setProvider(e.target.value as SetupProvider)}
        >
          {providers.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
      </label>
      <button disabled={busy} onClick={() => void perform("open")}>
        Review manual sign-in
      </button>
      <button disabled={busy} onClick={() => void perform("list")}>
        Refresh sign-in sessions
      </button>
      {error && <p role="alert">{error}</p>}
      {sessions.map((s) => (
        <div key={s.id}>
          <p>
            {s.profile_name}: {s.state}. Account identity is not verified.
          </p>
          {s.state !== "STOPPED" && (
            <button disabled={busy} onClick={() => void perform("close", s.id)}>
              Close sign-in browser
            </button>
          )}
        </div>
      ))}
    </section>
  );
}
