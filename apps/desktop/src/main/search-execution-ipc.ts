import { invalidateProviderSetupReview } from "./provider-setup-ipc.js";
import { invalidateRecurringSearchReview } from "./recurring-search-ipc.js";
import { BrowserWindow, dialog, ipcMain } from "electron";
import type {
  SearchExecutionApi,
  SearchExecutionView,
  SearchPolicyReference,
} from "@job-apply-pro/contracts";
import { assertPlanningSender } from "./application-planning-ipc.js";

const generations = new Map<number, number>();
export function invalidateSearchExecutionReview(sender: number): void {
  invalidateRecurringSearchReview(sender);
  invalidateProviderSetupReview(sender);
  generations.set(sender, (generations.get(sender) ?? 0) + 1);
}
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
function id(value: unknown): string {
  if (typeof value !== "string" || !uuid.test(value))
    throw new TypeError("Invalid search identity.");
  return value;
}
function reference(value: unknown): SearchPolicyReference {
  if (
    !value ||
    typeof value !== "object" ||
    Array.isArray(value) ||
    ![Object.prototype, null].includes(Object.getPrototypeOf(value)) ||
    Reflect.ownKeys(value).length !== 2 ||
    !Object.hasOwn(value, "policy_id") ||
    !Object.hasOwn(value, "revision")
  )
    throw new TypeError("Invalid search reference.");
  const item = value as Record<string, unknown>;
  if (
    typeof item.revision !== "number" ||
    !Number.isSafeInteger(item.revision) ||
    item.revision < 1
  )
    throw new TypeError("Invalid search revision.");
  return { policy_id: id(item.policy_id), revision: item.revision };
}
function scope(
  view: SearchExecutionView,
  profile: string,
  execution?: string,
): void {
  id(view.id);
  const p = view.scope.policy,
    b = view.scope.account;
  if (
    view.profile_id !== profile ||
    view.scope.profile_id !== profile ||
    view.scope.execution_id !== view.id ||
    (execution && view.id !== execution) ||
    p.policy.profile_id !== profile ||
    b.binding.profile_id !== profile ||
    p.policy.account_binding_id !== b.binding.id ||
    p.policy.account_binding_revision !== b.revision ||
    p.policy.portal !== b.binding.portal ||
    !p.policy.enabled ||
    !b.binding.enabled ||
    !p.policy.saved_search_url
  )
    throw new Error("Exact saved-search candidate or account scope changed.");
  const url = new URL(p.policy.saved_search_url);
  if (
    url.protocol !== "https:" ||
    url.username ||
    url.password ||
    url.hash ||
    !b.binding.allowed_origins.includes(url.origin)
  )
    throw new Error("Saved-search origin changed.");
}

export function registerSearchExecutionIpc(client: SearchExecutionApi): void {
  const pending = new Set<number>();
  ipcMain.handle("search-execution:cancel", (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    if (args.length !== 1) throw new TypeError("Invalid search request.");
    id(args[0]);
    invalidateSearchExecutionReview(event.sender.id);
  });
  ipcMain.handle("search-execution:list", (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    if (args.length !== 1) throw new TypeError("Invalid search request.");
    const profile = id(args[0]);
    invalidateSearchExecutionReview(event.sender.id);
    return client.listSearchExecutions(profile);
  });
  ipcMain.handle("search-execution:close", (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    if (args.length !== 2) throw new TypeError("Invalid search request.");
    const profile = id(args[0]),
      execution = id(args[1]);
    invalidateSearchExecutionReview(event.sender.id);
    return client.closeSearchExecution(profile, execution);
  });
  for (const operation of ["open", "capture"] as const) {
    ipcMain.handle(
      `search-execution:${operation}`,
      async (event, ...args: unknown[]) => {
        assertPlanningSender(event);
        if (args.length !== 2) throw new TypeError("Invalid search request.");
        const profile = id(args[0]),
          sender = event.sender.id;
        const ref = operation === "open" ? reference(args[1]) : null;
        const execution = operation === "capture" ? id(args[1]) : undefined;
        if (pending.has(sender))
          throw new Error(
            "A saved-search execution review is already pending.",
          );
        pending.add(sender);
        const generation = generations.get(sender) ?? 0;
        const check = () => {
          assertPlanningSender(event);
          if ((generations.get(sender) ?? 0) !== generation)
            throw new Error("Search review cancelled or candidate changed.");
        };
        try {
          const preview = structuredClone(
            ref
              ? await client.previewSearchOpen(profile, ref)
              : await client.previewSearchAccount(profile, execution!),
          );
          check();
          scope(preview, profile, execution);
          if (
            ref &&
            (preview.scope.policy.policy.id !== ref.policy_id ||
              preview.scope.policy.revision !== ref.revision)
          )
            throw new Error("Saved-search revision changed.");
          if (operation === "capture" && preview.state === "HELD")
            return preview;
          if (
            (operation === "open" && preview.state !== "PREPARED") ||
            (operation === "capture" &&
              (preview.state !== "AWAITING_ACCOUNT" || !preview.account_review))
          )
            throw new Error("Saved search is not ready for this review.");
          const expires =
            operation === "open"
              ? preview.expires_at
              : preview.account_review!.expires_at;
          const reviewFingerprint =
            operation === "open"
              ? preview.open_review_fingerprint
              : preview.account_review!.review_fingerprint;
          if (
            !/^[a-f0-9]{64}$/.test(reviewFingerprint) ||
            !(Date.parse(expires) > Date.now())
          )
            throw new Error("Saved-search review expired.");
          const result = await dialog.showMessageBox(
            BrowserWindow.fromWebContents(event.sender)!,
            {
              type: "question",
              title:
                operation === "open"
                  ? "Open this exact saved search?"
                  : "Capture this reviewed account's search?",
              message:
                operation === "open"
                  ? `Open ${preview.scope.policy.policy.portal} for candidate ${profile}?`
                  : "Confirm the visible browser shows the intended existing account for this candidate.",
              detail:
                `${JSON.stringify(
                  {
                    candidate: profile,
                    policy: preview.scope.policy,
                    account: preview.scope.account,
                    session: preview.scope.browser_session_id,
                    captured_account: preview.account_review,
                  },
                  null,
                  2,
                )}\n\n` +
                (operation === "open"
                  ? "This opens only the exact saved URL in the existing browser profile. A separate account review is required before capturing results."
                  : "Review the actual visible account, not just the page title. This captures one page and saves bounded results with UNKNOWN holds. The search browser remains open until you close it.") +
                " No pagination, form filling, uploads, job import or application submission is authorized.",
              buttons: [
                "Cancel",
                operation === "open"
                  ? "Open saved search"
                  : "Capture reviewed account",
              ],
              defaultId: 0,
              cancelId: 0,
              noLink: true,
            },
          );
          check();
          if (result.response !== 1) return null;
          if (!(Date.parse(expires) > Date.now()))
            throw new Error("Saved-search review expired.");
          return operation === "open"
            ? await client.openReviewedSearch(profile, preview.id, {
                expected_review_fingerprint: reviewFingerprint,
                confirmation_phrase: "OPEN EXACT SAVED SEARCH",
              })
            : await client.captureReviewedSearch(profile, preview.id, {
                expected_review_fingerprint: reviewFingerprint,
                confirmation_phrase: "CAPTURE REVIEWED SEARCH ACCOUNT",
              });
        } finally {
          pending.delete(sender);
        }
      },
    );
  }
}
