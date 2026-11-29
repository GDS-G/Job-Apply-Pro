import { BrowserWindow, dialog, ipcMain } from "electron";
import type {
  RecurringSearchApi,
  RecurringSearchCommand,
  RecurringSearchGrant,
  RecurringSearchControl,
} from "@job-apply-pro/contracts";
import { assertPlanningSender } from "./application-planning-ipc.js";
const generations = new Map<number, number>();
export function invalidateRecurringSearchReview(sender: number): void {
  generations.set(sender, (generations.get(sender) ?? 0) + 1);
}
function id(v: unknown): string {
  if (
    typeof v !== "string" ||
    !/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(v)
  )
    throw new TypeError("Invalid recurring search identity.");
  return v;
}
function object(v: unknown, keys: string[]): Record<string, unknown> {
  if (
    !v ||
    typeof v !== "object" ||
    Array.isArray(v) ||
    ![Object.prototype, null].includes(Object.getPrototypeOf(v)) ||
    Reflect.ownKeys(v).length !== keys.length ||
    Reflect.ownKeys(v).some((k) => typeof k !== "string" || !keys.includes(k))
  )
    throw new TypeError("Invalid recurring search request.");
  return v as Record<string, unknown>;
}
function integer(v: unknown, low: number, high: number): number {
  if (typeof v !== "number" || !Number.isSafeInteger(v) || v < low || v > high)
    throw new TypeError("Invalid recurring search bound.");
  return v;
}
function command(v: unknown): RecurringSearchCommand {
  const r = object(v, [
    "source_execution_id",
    "time_zone",
    "hour",
    "minute",
    "weekdays",
    "expires_at",
    "max_runs",
    "max_results_per_run",
  ]);
  if (typeof r.time_zone !== "string" || r.time_zone.length > 100)
    throw new TypeError("Invalid time zone.");
  new Intl.DateTimeFormat("en-US", { timeZone: r.time_zone });
  if (
    !Array.isArray(r.weekdays) ||
    !r.weekdays.length ||
    r.weekdays.length > 7 ||
    new Set(r.weekdays).size !== r.weekdays.length
  )
    throw new TypeError("Invalid weekdays.");
  const weekdays = r.weekdays.map((v) => integer(v, 0, 6));
  if (
    typeof r.expires_at !== "string" ||
    !/(Z|[+-]\d\d:\d\d)$/.test(r.expires_at) ||
    !(Date.parse(r.expires_at) > Date.now()) ||
    Date.parse(r.expires_at) > Date.now() + 31 * 86400000
  )
    throw new TypeError("Invalid recurring expiry.");
  return {
    source_execution_id: id(r.source_execution_id),
    time_zone: r.time_zone,
    hour: integer(r.hour, 0, 23),
    minute: integer(r.minute, 0, 59),
    weekdays,
    expires_at: r.expires_at,
    max_runs: integer(r.max_runs, 1, 31),
    max_results_per_run: integer(r.max_results_per_run, 1, 100),
  };
}
function scope(g: RecurringSearchGrant, p: string): void {
  const s = g.scope,
    a = s.account,
    b = a.binding,
    w = s.policy,
    q = w.policy;
  id(g.id);
  integer(g.revision, 1, Number.MAX_SAFE_INTEGER);
  if (
    g.profile_id !== p ||
    s.profile_id !== p ||
    q.profile_id !== p ||
    b.profile_id !== p ||
    g.schedule.profile_id !== p ||
    q.account_binding_id !== b.id ||
    q.account_binding_revision !== a.revision ||
    q.portal !== b.portal ||
    !q.enabled ||
    !b.enabled ||
    q.max_pages !== 1 ||
    !q.saved_search_url ||
    g.schedule.id !== q.id ||
    !g.schedule.enabled ||
    g.schedule.max_catch_up_days !== 0 ||
    g.schedule.max_jobs_per_run !== g.max_results_per_run ||
    g.max_results_per_run > q.max_results ||
    s.execution_id !== g.source_execution_id ||
    g.schedule.search_policies?.length !== 1 ||
    g.schedule.search_policies[0]?.policy_id !== q.id ||
    g.schedule.search_policies[0]?.revision !== w.revision
  )
    throw new Error("Recurring search scope changed.");
  const u = new URL(q.saved_search_url);
  if (
    u.protocol !== "https:" ||
    u.username ||
    u.password ||
    u.hash ||
    !b.allowed_origins.includes(u.origin)
  )
    throw new Error("Recurring search origin changed.");
  for (const f of [
    g.review_fingerprint,
    g.account_context_fingerprint,
    g.candidate_fingerprint,
  ])
    if (!/^[a-f0-9]{64}$/.test(f))
      throw new Error("Invalid recurring fingerprint.");
}
function review(
  g: RecurringSearchGrant,
  p: string,
  c: RecurringSearchCommand,
): void {
  scope(g, p);
  if (
    g.state !== "PREVIEW" ||
    g.source_execution_id !== c.source_execution_id ||
    g.schedule.time_zone !== c.time_zone ||
    g.schedule.hour !== c.hour ||
    g.schedule.minute !== c.minute ||
    JSON.stringify([...g.schedule.weekdays].sort()) !==
      JSON.stringify([...c.weekdays].sort()) ||
    Date.parse(g.expires_at) !== Date.parse(c.expires_at) ||
    g.max_runs !== c.max_runs ||
    g.max_results_per_run !== c.max_results_per_run ||
    !(Date.parse(g.review_expires_at) > Date.now()) ||
    !(Date.parse(g.expires_at) > Date.now())
  )
    throw new Error("Recurring search review changed or expired.");
}
export function registerRecurringSearchIpc(client: RecurringSearchApi): void {
  const pending = new Set<number>();
  ipcMain.handle("recurring-search:cancel", (e, ...args: unknown[]) => {
    assertPlanningSender(e);
    if (args.length !== 1) throw new TypeError("Invalid request.");
    id(args[0]);
    invalidateRecurringSearchReview(e.sender.id);
  });
  ipcMain.handle("recurring-search:list", async (e, ...args: unknown[]) => {
    assertPlanningSender(e);
    if (args.length !== 1) throw new TypeError("Invalid request.");
    const p = id(args[0]);
    invalidateRecurringSearchReview(e.sender.id);
    const rows = await client.listRecurringSearches(p);
    rows.forEach((g) => scope(g, p));
    return rows;
  });
  ipcMain.handle(
    "recurring-search:occurrences",
    async (e, ...args: unknown[]) => {
      assertPlanningSender(e);
      if (args.length !== 2) throw new TypeError("Invalid request.");
      const p = id(args[0]),
        g = id(args[1]);
      const rows = await client.listRecurringSearchOccurrences(p, g);
      if (
        rows.some(
          (r) =>
            r.profile_id !== p ||
            r.scope.profile_id !== p ||
            r.grant_id !== g ||
            r.applications_created !== 0,
        )
      )
        throw new Error("Recurring history scope changed.");
      return rows;
    },
  );
  for (const op of ["review", "control"] as const)
    ipcMain.handle(`recurring-search:${op}`, async (e, ...args: unknown[]) => {
      assertPlanningSender(e);
      if (args.length !== (op === "review" ? 2 : 3))
        throw new TypeError("Invalid request.");
      const p = id(args[0]),
        sender = e.sender.id,
        frame = e.senderFrame;
      const c = op === "review" ? command(args[1]) : null;
      const grantId = op === "control" ? id(args[1]) : null;
      let control: RecurringSearchControl | null = null;
      if (op === "control") {
        const r = object(args[2], ["expected_revision", "action"]);
        if (r.action !== "PAUSE" && r.action !== "REVOKE")
          throw new TypeError("Invalid control.");
        control = {
          expected_revision: integer(
            r.expected_revision,
            1,
            Number.MAX_SAFE_INTEGER,
          ),
          action: r.action,
        };
      }
      if (pending.has(sender))
        throw new Error("Recurring search review already pending.");
      pending.add(sender);
      const generation = generations.get(sender) ?? 0;
      const check = () => {
        assertPlanningSender(e);
        if (
          frame !== e.sender.mainFrame ||
          (generations.get(sender) ?? 0) !== generation
        )
          throw new Error("Recurring search review cancelled.");
      };
      try {
        const g = structuredClone(
          c
            ? await client.previewRecurringSearch(p, c)
            : (await client.listRecurringSearches(p)).find(
                (g) => g.id === grantId,
              ),
        );
        check();
        if (!g) throw new Error("Recurring search grant unavailable.");
        scope(g, p);
        if (c) review(g, p, c);
        else if (g.revision !== control!.expected_revision)
          throw new Error("Recurring search revision changed.");
        const choice = await dialog.showMessageBox(
          BrowserWindow.fromWebContents(e.sender)!,
          {
            type: "warning",
            title: c
              ? "Allow recurring read-only search?"
              : `${control!.action} recurring search?`,
            message: c
              ? "Authorize only this bounded saved-search discovery."
              : "Stop future discovery under this grant.",
            detail:
              JSON.stringify(
                {
                  candidate: p,
                  provider: g.scope.policy.policy.portal,
                  account: g.scope.account,
                  policy: g.scope.policy,
                  account_fingerprint: g.account_context_fingerprint,
                  candidate_fingerprint: g.candidate_fingerprint,
                  schedule: g.schedule,
                  max_runs: g.max_runs,
                  max_results_per_run: g.max_results_per_run,
                  expires_at: g.expires_at,
                },
                null,
                2,
              ) +
              "\n\nThe app must remain open. Only today's due occurrence runs; no missed catch-up. Restart holds this permission and requires a fresh account capture and new review. Maximum 20 searches per candidate per UTC day. Local filtering, deduplication and a review queue only. UNKNOWN listings stay held. No login, pagination, application authority, application transmission, form filling, uploads or submission. No automatic retry after uncertain actions. Pause or revoke cannot undo an in-flight read.",
            buttons: [
              "Cancel",
              c ? "Allow recurring read-only search" : control!.action,
            ],
            defaultId: 0,
            cancelId: 0,
            noLink: true,
          },
        );
        check();
        if (choice.response !== 1) return null;
        if (c) review(g, p, c);
        const result = c
          ? await client.approveRecurringSearch(p, g.id, {
              expected_revision: g.revision,
              expected_review_fingerprint: g.review_fingerprint,
              confirmation_phrase: "ALLOW RECURRING READ ONLY SEARCH",
            })
          : await client.controlRecurringSearch(p, g.id, control!);
        scope(result, p);
        if (
          result.id !== g.id ||
          result.source_execution_id !== g.source_execution_id ||
          result.review_fingerprint !== g.review_fingerprint ||
          result.account_context_fingerprint !==
            g.account_context_fingerprint ||
          result.candidate_fingerprint !== g.candidate_fingerprint ||
          result.expires_at !== g.expires_at ||
          result.max_runs !== g.max_runs ||
          result.max_results_per_run !== g.max_results_per_run ||
          result.revision <= g.revision ||
          result.state !==
            (c ? "ACTIVE" : control!.action === "PAUSE" ? "PAUSED" : "REVOKED")
        )
          throw new Error(
            "Recurring search outcome uncertain. Load history; do not repeat.",
          );
        return result;
      } finally {
        pending.delete(sender);
      }
    });
}
