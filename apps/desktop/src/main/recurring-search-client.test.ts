import { afterEach, expect, it, vi } from "vitest";
import { BackendClient } from "./backend-client.js";
afterEach(() => vi.unstubAllGlobals());
it("uses exact recurring resource routes and direct bodies", async () => {
  const fetcher = vi.fn().mockResolvedValue({ ok: true, json: async () => [] });
  vi.stubGlobal("fetch", fetcher);
  const client = new BackendClient("http://127.0.0.1:9999", "synthetic-token");
  const command = {
    source_execution_id: "source",
    time_zone: "UTC",
    hour: 9,
    minute: 0,
    weekdays: [0],
    expires_at: "2030-01-01T00:00:00Z",
    max_runs: 7,
    max_results_per_run: 20,
  };
  const approval = {
      expected_revision: 1,
      expected_review_fingerprint: "a".repeat(64),
      confirmation_phrase: "ALLOW RECURRING READ ONLY SEARCH" as const,
    },
    control = { expected_revision: 2, action: "PAUSE" as const };
  await client.listRecurringSearches("candidate /x");
  await client.previewRecurringSearch("candidate /x", command);
  await client.approveRecurringSearch("candidate /x", "grant /x", approval);
  await client.controlRecurringSearch("candidate /x", "grant /x", control);
  await client.listRecurringSearchOccurrences("candidate /x", "grant /x");
  const base =
    "http://127.0.0.1:9999/search/profiles/candidate%20%2Fx/recurring";
  expect(fetcher.mock.calls.map((c) => c[0])).toEqual([
    base,
    base + "/preview",
    base + "/grant%20%2Fx/approve",
    base + "/grant%20%2Fx/control",
    base + "/grant%20%2Fx/occurrences",
  ]);
  for (const [index, body] of [
    [1, command],
    [2, approval],
    [3, control],
  ] as const)
    expect(JSON.parse(fetcher.mock.calls[index]![1].body)).toEqual(body);
});
it("never retries uncertain recurring approval", async () => {
  const fetcher = vi.fn().mockRejectedValue(new Error("unknown"));
  vi.stubGlobal("fetch", fetcher);
  const c = new BackendClient("http://127.0.0.1:9999", "synthetic-token");
  await expect(
    c.approveRecurringSearch("candidate", "grant", {
      expected_revision: 1,
      expected_review_fingerprint: "a".repeat(64),
      confirmation_phrase: "ALLOW RECURRING READ ONLY SEARCH",
    }),
  ).rejects.toThrow();
  expect(fetcher).toHaveBeenCalledOnce();
});
