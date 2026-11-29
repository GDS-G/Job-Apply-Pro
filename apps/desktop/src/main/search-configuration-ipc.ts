import { invalidateSearchExecutionReview } from "./search-execution-ipc.js";
import { BrowserWindow, dialog, ipcMain } from "electron";
import type {
  AccountBindingUpdate,
  SearchPolicyUpdate,
  SearchConfigurationApi,
  BrowserProfileSnapshot,
  ProviderAccountBinding,
  SearchConfiguration,
} from "@job-apply-pro/contracts";
import { assertPlanningSender } from "./application-planning-ipc.js";

const portals = [
  "LINKEDIN",
  "DICE",
  "CAREERBUILDER",
  "INDEED",
  "GLASSDOOR",
  "MONSTER",
  "ZIPRECRUITER",
  "GREENHOUSE",
];
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
function record(value: unknown, keys: string[]): Record<string, unknown> {
  if (
    !value ||
    typeof value !== "object" ||
    Array.isArray(value) ||
    ![Object.prototype, null].includes(Object.getPrototypeOf(value)) ||
    Reflect.ownKeys(value).length !== keys.length ||
    Reflect.ownKeys(value).some(
      (k) => typeof k !== "string" || !keys.includes(k),
    )
  )
    throw new TypeError("Invalid saved-search configuration.");
  return value as Record<string, unknown>;
}
function text(value: unknown, max = 2000): string {
  if (
    typeof value !== "string" ||
    !value ||
    value !== value.trim() ||
    value.length > max ||
    [...value].some((character) => {
      const code = character.charCodeAt(0);
      return code < 32 || (code >= 127 && code <= 159);
    })
  )
    throw new TypeError("Invalid configuration text.");
  return value;
}
function id(value: unknown): string {
  const v = text(value, 36);
  if (!uuid.test(v))
    throw new TypeError("Invalid candidate or configuration id.");
  return v;
}
function integer(value: unknown, min: number, max: number): number {
  if (
    typeof value !== "number" ||
    !Number.isSafeInteger(value) ||
    value < min ||
    value > max
  )
    throw new TypeError("Invalid configuration number.");
  return value;
}
function bool(value: unknown): boolean {
  if (typeof value !== "boolean")
    throw new TypeError("Invalid configuration flag.");
  return value;
}
function origin(value: unknown, exact = true): string {
  const s = text(value),
    url = new URL(s);
  if (
    url.protocol !== "https:" ||
    url.username ||
    url.password ||
    url.hash ||
    /\s/.test(s) ||
    url.hostname.includes("*") ||
    (url.port && url.port !== "443") ||
    (exact && url.origin !== s)
  )
    throw new TypeError("Use an exact HTTPS origin without credentials.");
  return url.origin;
}
function terms(value: unknown): void {
  if (!Array.isArray(value) || value.length > 50)
    throw new TypeError("Invalid filter terms.");
  value.forEach((v) => text(v, 200));
}
function commandValue(
  profile: string,
  kind: "binding" | "policy",
  value: unknown,
): AccountBindingUpdate | SearchPolicyUpdate {
  const command = record(value, [kind, "expected_revision"]);
  integer(command.expected_revision, 0, Number.MAX_SAFE_INTEGER);
  const keys =
    kind === "binding"
      ? [
          "id",
          "profile_id",
          "portal",
          "browser_engine",
          "browser_profile_name",
          "allowed_origins",
          "enabled",
        ]
      : [
          "id",
          "profile_id",
          "account_binding_id",
          "account_binding_revision",
          "portal",
          "enabled",
          "saved_search_url",
          "greenhouse_board_token",
          "max_pages",
          "max_results",
          "filters",
        ];
  const v = record(command[kind], keys);
  id(v.id);
  if (id(v.profile_id) !== profile)
    throw new TypeError("Candidate scope mismatch.");
  if (!portals.includes(String(v.portal)))
    throw new TypeError("Unsupported search provider.");
  bool(v.enabled);
  if (kind === "binding") {
    if (
      !["chromium", "chrome", "msedge"].includes(String(v.browser_engine)) ||
      !/^[A-Za-z0-9_-]{1,80}$/.test(text(v.browser_profile_name, 80))
    )
      throw new TypeError("Invalid existing browser profile.");
    if (
      !Array.isArray(v.allowed_origins) ||
      !v.allowed_origins.length ||
      v.allowed_origins.length > 20 ||
      new Set(v.allowed_origins).size !== v.allowed_origins.length
    )
      throw new TypeError("Invalid origins.");
    v.allowed_origins.forEach((o) => origin(o));
  } else {
    id(v.account_binding_id);
    integer(v.account_binding_revision, 1, Number.MAX_SAFE_INTEGER);
    integer(v.max_pages, 1, 10);
    integer(v.max_results, 1, 100);
    if ((v.saved_search_url === null) === (v.greenhouse_board_token === null))
      throw new TypeError("Choose one search source.");
    if (v.saved_search_url !== null) origin(v.saved_search_url, false);
    if (
      v.greenhouse_board_token !== null &&
      (v.portal !== "GREENHOUSE" ||
        !/^[A-Za-z0-9_-]{1,100}$/.test(text(v.greenhouse_board_token, 100)))
    )
      throw new TypeError("Invalid Greenhouse board token.");
    const f = record(v.filters, [
      "titles",
      "employers",
      "locations",
      "required_keywords",
      "excluded_keywords",
      "remote",
      "minimum_compensation",
      "maximum_posting_age_days",
      "maximum_travel_percent",
      "clearance",
      "sponsorship",
      "industry",
      "seniority",
    ]);
    for (const key of [
      "titles",
      "employers",
      "locations",
      "required_keywords",
      "excluded_keywords",
    ])
      terms(f[key]);
    for (const key of ["remote", "sponsorship"])
      if (f[key] !== null) bool(f[key]);
    for (const key of [
      "minimum_compensation",
      "maximum_posting_age_days",
      "maximum_travel_percent",
    ])
      if (f[key] !== null)
        integer(
          f[key],
          0,
          key === "maximum_travel_percent" ? 100 : Number.MAX_SAFE_INTEGER,
        );
    for (const key of ["clearance", "industry", "seniority"])
      if (f[key] !== null) text(f[key], 200);
  }
  if (JSON.stringify(command).length > 20000)
    throw new TypeError("Configuration is too large.");
  return structuredClone(command) as unknown as
    AccountBindingUpdate | SearchPolicyUpdate;
}
function validateBinding(
  binding: ProviderAccountBinding,
  profiles: BrowserProfileSnapshot[],
): void {
  const matches = profiles.filter(
    (p) =>
      p.engine === binding.browser_engine &&
      p.profile_name === binding.browser_profile_name,
  );
  if (
    matches.length !== 1 ||
    matches[0]!.state !== "AVAILABLE" ||
    !binding.allowed_origins.every((o) =>
      matches[0]!.allowed_origins.includes(o),
    )
  )
    throw new Error("Existing browser profile or exact origin scope changed.");
}
function validateCurrent(
  profile: string,
  command: AccountBindingUpdate | SearchPolicyUpdate,
  config: SearchConfiguration,
  profiles: BrowserProfileSnapshot[],
): void {
  if ("binding" in command) {
    const prior = config.bindings.find(
      (b) => b.binding.id === command.binding.id,
    );
    if (
      (prior?.revision ?? 0) !== command.expected_revision ||
      (prior && prior.binding.profile_id !== profile)
    )
      throw new Error("Binding revision changed.");
    validateBinding(command.binding, profiles);
  } else {
    const policy = command.policy;
    const prior = config.policies.find((p) => p.policy.id === policy.id);
    const account = config.bindings.find(
      (b) => b.binding.id === policy.account_binding_id,
    );
    if (
      (prior?.revision ?? 0) !== command.expected_revision ||
      !account ||
      account.revision !== policy.account_binding_revision ||
      account.binding.profile_id !== profile ||
      account.binding.portal !== policy.portal
    )
      throw new Error("Search policy or account revision changed.");
    const sourceOrigin = policy.saved_search_url
      ? origin(policy.saved_search_url, false)
      : "https://boards-api.greenhouse.io";
    if (!account.binding.allowed_origins.includes(sourceOrigin))
      throw new Error("Search source is outside the bound origins.");
    validateBinding(account.binding, profiles);
  }
}
export function registerSearchConfigurationIpc(
  client: SearchConfigurationApi & {
    listBrowserProfiles(): Promise<BrowserProfileSnapshot[]>;
  },
): void {
  const generations = new Map<number, number>();
  const pending = new Set<number>();
  function advance(sender: number): number {
    invalidateSearchExecutionReview(sender);
    const next = (generations.get(sender) ?? 0) + 1;
    generations.set(sender, next);
    return next;
  }
  ipcMain.handle("search:get", (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    if (args.length !== 1) throw new TypeError("Invalid search request.");
    const profile = id(args[0]);
    advance(event.sender.id);
    return client.getSearchConfiguration(profile);
  });
  ipcMain.handle("search:cancel-review", (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    if (args.length !== 1) throw new TypeError("Invalid search request.");
    id(args[0]);
    advance(event.sender.id);
  });
  ipcMain.handle("search:captured-results", (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    if (args.length !== 2)
      throw new TypeError("Invalid captured search request.");
    const profile = id(args[0]),
      value = record(args[1], [
        "reference",
        "run_id",
        "browser_session_id",
        "page_fingerprint",
      ]);
    const reference = record(value.reference, ["policy_id", "revision"]);
    return client.reviewCapturedSearch(profile, {
      reference: {
        policy_id: id(reference.policy_id),
        revision: integer(reference.revision, 1, Number.MAX_SAFE_INTEGER),
      },
      run_id: id(value.run_id),
      browser_session_id: id(value.browser_session_id),
      page_fingerprint: text(value.page_fingerprint, 200),
    });
  });
  for (const kind of ["binding", "policy"] as const)
    ipcMain.handle(`search:${kind}`, async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      if (args.length !== 2) throw new TypeError("Invalid search request.");
      const profile = id(args[0]),
        command = commandValue(profile, kind, args[1]),
        sender = event.sender.id;
      if (pending.has(sender))
        throw new Error("A saved-search review is already pending.");
      const generation = generations.get(sender) ?? 0;
      pending.add(sender);
      const check = () => {
        assertPlanningSender(event);
        if ((generations.get(sender) ?? 0) !== generation)
          throw new Error("Search review was cancelled or candidate changed.");
      };
      try {
        const validate = async () => {
          const [config, browsers] = await Promise.all([
            client.getSearchConfiguration(profile),
            client.listBrowserProfiles(),
          ]);
          check();
          validateCurrent(profile, command, config, browsers);
        };
        await validate();
        const result = await dialog.showMessageBox(
          BrowserWindow.fromWebContents(event.sender)!,
          {
            type: "question",
            title: "Save local search configuration?",
            message: `Candidate ${profile}: save ${kind === "binding" ? "provider account binding" : "saved search policy"}?`,
            detail: `${JSON.stringify(command, null, 2)}\n\nThis saves local configuration only. It does not sign in, create a browser profile, visit a site, or enable autonomous discovery or applications. Unknown filter evidence is not eligible.`,
            buttons: ["Cancel", "Save configuration"],
            defaultId: 0,
            cancelId: 0,
            noLink: true,
          },
        );
        if (result.response !== 1) return null;
        await validate();
        check();
        return "binding" in command
          ? await client.saveAccountBinding(profile, command)
          : await client.saveSearchPolicy(profile, command);
      } finally {
        pending.delete(sender);
      }
    });
}
