import { ipcMain } from "electron";
import type {
  RecurringPreparationApi,
  RecurringPreparationCommand,
  RecurringPreparationView,
} from "@job-apply-pro/contracts";
import { assertPlanningSender } from "./application-planning-ipc.js";

function bounded(value: unknown, pattern: RegExp): string {
  if (
    typeof value !== "string" ||
    [...value].some((c) => c.charCodeAt(0) < 32 || c.charCodeAt(0) === 127) ||
    !pattern.test(value)
  )
    throw new TypeError("Invalid local preparation request.");
  return value;
}
const uuid =
  /^[a-f0-9]{8}-[a-f0-9]{4}-[1-5][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;
const hash = /^[a-f0-9]{64}$/;
function command(value: unknown): RecurringPreparationCommand {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new TypeError("Invalid preparation.");
  const r = value as Record<string, unknown>;
  if (
    Object.keys(r).sort().join(",") !==
    "canonical_identity,expected_page_fingerprint,occurrence_id"
  )
    throw new TypeError("Invalid preparation fields.");
  return {
    occurrence_id: bounded(r.occurrence_id, hash),
    canonical_identity: bounded(r.canonical_identity, hash),
    expected_page_fingerprint: bounded(
      r.expected_page_fingerprint,
      /^.{1,200}$/,
    ),
  };
}
function scoped(
  row: RecurringPreparationView,
  profile: string,
  identity?: string,
): RecurringPreparationView {
  const p = row.preparation;
  bounded(p.id, uuid);
  bounded(p.occurrence_id, hash);
  bounded(p.grant_id, uuid);
  bounded(p.source_fingerprint, hash);
  bounded(p.listing.canonical_identity, hash);
  if (
    p.profile_id !== profile ||
    p.state !== "NEEDS_FULL_POSTING" ||
    p.applications_created !== 0 ||
    !p.listing.assessment.eligible ||
    p.listing.assessment.outcome !== "MATCH" ||
    !["NEW_ELIGIBLE", "DUPLICATE"].includes(p.listing.disposition) ||
    (identity && p.listing.canonical_identity !== identity)
  )
    throw new Error("Local preparation scope changed.");
  if (row.reviewed_workflow_id !== null)
    bounded(row.reviewed_workflow_id, /^.{1,100}$/);
  return row;
}
export function registerRecurringPreparationIpc(
  client: RecurringPreparationApi,
): void {
  const pending = new Set<number>();
  ipcMain.handle(
    "recurring-preparation:list",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      if (args.length !== 1) throw new TypeError("Invalid request.");
      const profile = bounded(args[0], uuid);
      const result = await client.listRecurringPreparations(profile);
      if (!Array.isArray(result) || result.length > 100)
        throw new Error("Preparation list is unbounded.");
      return result.map((row) => scoped(row, profile));
    },
  );
  ipcMain.handle(
    "recurring-preparation:prepare",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      if (args.length !== 2) throw new TypeError("Invalid request.");
      const profile = bounded(args[0], uuid),
        input = command(args[1]);
      if (pending.has(event.sender.id))
        throw new Error("Local preparation already pending.");
      pending.add(event.sender.id);
      try {
        return scoped(
          await client.prepareRecurringListing(profile, input),
          profile,
          input.canonical_identity,
        );
      } finally {
        pending.delete(event.sender.id);
      }
    },
  );
}
