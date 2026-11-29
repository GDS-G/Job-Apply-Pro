import { ProviderSetupPanel } from "./ProviderSetupPanel";
import { LiveSearchPanel } from "./LiveSearchPanel";
import { CapturedSearchReviewPanel } from "./CapturedSearchReviewPanel";
import { useEffect, useRef, useState } from "react";
import type {
  BrowserProfileSnapshot,
  SearchConfiguration,
  SearchFilters,
  SearchPolicy,
  ProviderAccountBinding,
  PortalKind,
} from "@job-apply-pro/contracts";
const providers: PortalKind[] = [
  "LINKEDIN",
  "DICE",
  "CAREERBUILDER",
  "INDEED",
  "GLASSDOOR",
  "MONSTER",
  "ZIPRECRUITER",
  "GREENHOUSE",
];
const termFields = [
  "titles",
  "employers",
  "locations",
  "required_keywords",
  "excluded_keywords",
] as const;
const numberFields = [
  "minimum_compensation",
  "maximum_posting_age_days",
  "maximum_travel_percent",
] as const;
const textFields = ["clearance", "industry", "seniority"] as const;
const label = (value: string) => value.replaceAll("_", " ");
export function SearchConfigurationPanel({
  profileId,
  onSelectWorkflow,
}: {
  profileId: string;
  onSelectWorkflow?: ((workflowId: string) => void) | undefined;
}) {
  const [snapshot, setSnapshot] = useState<SearchConfiguration | null>(null);
  const [browsers, setBrowsers] = useState<BrowserProfileSnapshot[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [epoch, setEpoch] = useState(0);
  const generation = useRef(0),
    pending = useRef(false);
  const api = window.jobApplyPro.workbench;
  useEffect(() => {
    const current = ++generation.current;
    setSnapshot(null);
    setBrowsers([]);
    setError("");
    setNotice("");
    setBusy(true);
    pending.current = true;
    void Promise.all([
      api.getSearchConfiguration(profileId),
      api.listBrowserProfiles(),
    ])
      .then(
        ([config, profiles]) => {
          if (generation.current === current) {
            setSnapshot(config);
            setBrowsers(profiles);
          }
        },
        () => {
          if (generation.current === current)
            setError("Could not load saved-search configuration.");
        },
      )
      .finally(() => {
        if (generation.current === current) {
          pending.current = false;
          setBusy(false);
        }
      });
    return () => {
      generation.current++;
      void api
        .cancelSearchConfigurationReview(profileId)
        .catch(() => undefined);
    };
  }, [profileId, api]);
  async function reload() {
    if (pending.current) return;
    const current = generation.current;
    pending.current = true;
    setBusy(true);
    try {
      const [config, profiles] = await Promise.all([
        api.getSearchConfiguration(profileId),
        api.listBrowserProfiles(),
      ]);
      if (current === generation.current) {
        setSnapshot(config);
        setBrowsers(profiles);
        setError("");
        setNotice("");
        setEpoch((e) => e + 1);
      }
    } catch {
      if (current === generation.current)
        setError("Could not reload saved-search configuration.");
    } finally {
      if (current === generation.current) {
        pending.current = false;
        setBusy(false);
      }
    }
  }
  async function save(form: HTMLFormElement, kind: "binding" | "policy") {
    if (!snapshot || pending.current) return;
    const current = generation.current,
      data = new FormData(form);
    pending.current = true;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      let result: unknown;
      if (kind === "binding") {
        const prior = snapshot.bindings.find(
          (b) => b.binding.id === data.get("id"),
        );
        const browser = browsers[Number(data.get("browser"))];
        if (!browser || browser.state !== "AVAILABLE")
          throw new Error("Browser unavailable");
        const binding: ProviderAccountBinding = {
          id: prior?.binding.id ?? crypto.randomUUID(),
          profile_id: profileId,
          portal: String(data.get("portal")) as PortalKind,
          browser_engine: browser.engine,
          browser_profile_name: browser.profile_name,
          allowed_origins: String(data.get("origins"))
            .split(/\r?\n/)
            .map((s) => s.trim())
            .filter(Boolean),
          enabled: data.get("enabled") === "on",
        };
        result = await api.saveAccountBinding(profileId, {
          binding,
          expected_revision: prior?.revision ?? 0,
        });
      } else {
        const prior = snapshot.policies.find(
          (p) => p.policy.id === data.get("id"),
        );
        const account = snapshot.bindings.find(
          (b) => b.binding.id === data.get("account"),
        );
        if (!account) throw new Error("Binding unavailable");
        const filters = {} as SearchFilters;
        for (const key of termFields)
          filters[key] = String(data.get(key))
            .split(/\r?\n/)
            .map((s) => s.trim())
            .filter(Boolean);
        for (const key of numberFields)
          filters[key] = data.get(key) === "" ? null : Number(data.get(key));
        for (const key of textFields)
          filters[key] = String(data.get(key)).trim() || null;
        for (const key of ["remote", "sponsorship"] as const)
          filters[key] = data.get(key) === "" ? null : data.get(key) === "true";
        const policy: SearchPolicy = {
          id: prior?.policy.id ?? crypto.randomUUID(),
          profile_id: profileId,
          account_binding_id: account.binding.id,
          account_binding_revision: account.revision,
          portal: account.binding.portal,
          enabled: data.get("enabled") === "on",
          saved_search_url: String(data.get("url")).trim() || null,
          greenhouse_board_token: String(data.get("board")).trim() || null,
          max_pages: Number(data.get("pages")),
          max_results: Number(data.get("results")),
          filters,
        };
        result = await api.saveSearchPolicy(profileId, {
          policy,
          expected_revision: prior?.revision ?? 0,
        });
      }
      if (current !== generation.current) return;
      if (result === null) {
        setNotice("Save cancelled. No configuration was changed.");
        return;
      }
      const config = await api.getSearchConfiguration(profileId);
      if (current === generation.current) {
        setSnapshot(config);
        setEpoch((e) => e + 1);
        setNotice(
          "Configuration saved locally. Autonomous execution remains unavailable.",
        );
      }
    } catch {
      if (current === generation.current)
        setError(
          "Save could not be confirmed. Reload before retrying; the candidate, browser profile, or revision may have changed.",
        );
    } finally {
      if (current === generation.current) {
        pending.current = false;
        setBusy(false);
      }
    }
  }
  return (
    <section className="panel" aria-label="Saved-search configuration">
      <h2>Saved-search configuration</h2>
      <ProviderSetupPanel
        profileId={profileId}
        onClosed={() => void reload()}
      />
      <p>
        Bind an existing browser profile to this candidate and provider, then
        save a search. Saving does not sign in, create profiles, visit sites, or
        start applications. Autonomous search execution is not available yet.
      </p>
      <p>
        Only observed title, employer, location and description keywords can
        currently match. Remote status, compensation, posting age, travel,
        clearance, sponsorship, industry and seniority remain UNKNOWN when
        requested. Missing required evidence is never eligible.
      </p>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      <button type="button" disabled={busy} onClick={() => void reload()}>
        Reload saved searches
      </button>
      {snapshot && (
        <>
          <LiveSearchPanel
            key={`live-search-${profileId}-${epoch}`}
            profileId={profileId}
            configuration={snapshot}
            onSelectWorkflow={onSelectWorkflow}
          />
          <CapturedSearchReviewPanel
            key={`captures-${profileId}-${epoch}`}
            profileId={profileId}
            configuration={snapshot}
          />
          {!browsers.some((b) => b.state === "AVAILABLE") && (
            <p>
              No available existing browser profile. Finish or stop its active
              session before configuring a binding. This panel cannot create
              profiles or sign in.
            </p>
          )}
          {[...snapshot.bindings, { binding: null, revision: 0 }].map(
            ({ binding, revision }) => (
              <form
                key={`binding-${binding?.id ?? "new"}-${revision}-${epoch}`}
                aria-label={
                  binding
                    ? `Binding ${binding.portal} revision ${revision}`
                    : "New account binding"
                }
                onSubmit={(e) => {
                  e.preventDefault();
                  void save(e.currentTarget, "binding");
                }}
              >
                <fieldset disabled={busy}>
                  <legend>
                    {binding
                      ? `${binding.portal} account binding (revision ${revision})`
                      : "New account binding"}
                  </legend>
                  <input type="hidden" name="id" value={binding?.id ?? ""} />
                  <label>
                    Provider
                    <select
                      name="portal"
                      defaultValue={binding?.portal ?? "LINKEDIN"}
                    >
                      {providers.map((p) => (
                        <option key={p}>{p}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Existing browser profile
                    <select
                      name="browser"
                      required
                      defaultValue={
                        binding
                          ? browsers.findIndex(
                              (b) =>
                                b.engine === binding.browser_engine &&
                                b.profile_name === binding.browser_profile_name,
                            )
                          : ""
                      }
                    >
                      <option value="" disabled>
                        Choose existing profile
                      </option>
                      {browsers.map((b, i) => (
                        <option
                          key={`${b.engine}/${b.profile_name}`}
                          value={i}
                          disabled={b.state !== "AVAILABLE"}
                        >
                          {b.engine} / {b.profile_name} ({b.state})
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Allowed exact HTTPS origins (one per line)
                    <textarea
                      name="origins"
                      required
                      defaultValue={binding?.allowed_origins.join("\n") ?? ""}
                    />
                  </label>
                  <p>
                    Origins must already belong to the selected browser profile.
                    No wildcards or paths.
                  </p>
                  <label>
                    <input
                      name="enabled"
                      type="checkbox"
                      defaultChecked={binding?.enabled ?? false}
                    />
                    Enable saved binding policy
                  </label>
                  <button type="submit">Review and save binding</button>
                  <button type="reset">Discard binding edits</button>
                </fieldset>
              </form>
            ),
          )}
          {[...snapshot.policies, { policy: null, revision: 0 }].map(
            ({ policy, revision }) => (
              <form
                key={`policy-${policy?.id ?? "new"}-${revision}-${epoch}`}
                aria-label={
                  policy
                    ? `Search ${policy.portal} revision ${revision}`
                    : "New saved search"
                }
                onSubmit={(e) => {
                  e.preventDefault();
                  void save(e.currentTarget, "policy");
                }}
              >
                <fieldset disabled={busy || snapshot.bindings.length === 0}>
                  <legend>
                    {policy
                      ? `${policy.portal} search (revision ${revision})`
                      : "New saved search"}
                  </legend>
                  <input type="hidden" name="id" value={policy?.id ?? ""} />
                  <label>
                    Candidate account binding
                    <select
                      name="account"
                      required
                      defaultValue={policy?.account_binding_id ?? ""}
                    >
                      <option value="" disabled>
                        Choose saved binding
                      </option>
                      {snapshot.bindings.map((b) => (
                        <option key={b.binding.id} value={b.binding.id}>
                          {b.binding.portal} / {b.binding.browser_engine} /{" "}
                          {b.binding.browser_profile_name} (revision{" "}
                          {b.revision})
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Saved search HTTPS URL
                    <input
                      name="url"
                      type="url"
                      maxLength={2000}
                      defaultValue={policy?.saved_search_url ?? ""}
                    />
                  </label>
                  <label>
                    Greenhouse board token (instead of URL)
                    <input
                      name="board"
                      pattern="[A-Za-z0-9_-]+"
                      maxLength={100}
                      defaultValue={policy?.greenhouse_board_token ?? ""}
                    />
                  </label>
                  <label>
                    Maximum pages
                    <input
                      name="pages"
                      type="number"
                      min={1}
                      max={10}
                      required
                      defaultValue={policy?.max_pages ?? 1}
                    />
                  </label>
                  <label>
                    Maximum results
                    <input
                      name="results"
                      type="number"
                      min={1}
                      max={100}
                      required
                      defaultValue={policy?.max_results ?? 20}
                    />
                  </label>
                  {termFields.map((key) => (
                    <label key={key}>
                      {label(key)} (one per line)
                      <textarea
                        name={key}
                        defaultValue={policy?.filters[key].join("\n") ?? ""}
                      />
                    </label>
                  ))}
                  {numberFields.map((key) => (
                    <label key={key}>
                      {label(key)} (UNKNOWN)
                      <input
                        name={key}
                        type="number"
                        min={0}
                        max={key === "maximum_travel_percent" ? 100 : undefined}
                        defaultValue={policy?.filters[key] ?? ""}
                      />
                    </label>
                  ))}
                  {textFields.map((key) => (
                    <label key={key}>
                      {label(key)} (UNKNOWN)
                      <input
                        name={key}
                        maxLength={200}
                        defaultValue={policy?.filters[key] ?? ""}
                      />
                    </label>
                  ))}
                  {(["remote", "sponsorship"] as const).map((key) => (
                    <label key={key}>
                      {label(key)} (UNKNOWN)
                      <select
                        name={key}
                        defaultValue={
                          policy?.filters[key] == null
                            ? ""
                            : String(policy.filters[key])
                        }
                      >
                        <option value="">No requirement</option>
                        <option value="true">Required</option>
                        <option value="false">Must be absent</option>
                      </select>
                    </label>
                  ))}
                  <label>
                    <input
                      name="enabled"
                      type="checkbox"
                      defaultChecked={policy?.enabled ?? false}
                    />
                    Enable saved search policy
                  </label>
                  <button type="submit">Review and save search</button>
                  <button type="reset">Discard search edits</button>
                </fieldset>
              </form>
            ),
          )}
        </>
      )}
    </section>
  );
}
