import { afterEach, describe, expect, it, vi } from "vitest";
import { BackendClient } from "./backend-client.js";
import { context, grant } from "../test-fixtures/application-authority.js";
afterEach(() => vi.unstubAllGlobals());
describe("application authority backend client", () => {
  it("encodes exact resource identities and sends only approval/revision bodies", async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValue({ ok: true, json: async () => [] });
    vi.stubGlobal("fetch", fetcher);
    const c = new BackendClient("http://127.0.0.1:9999", "synthetic-token");
    const preview = {
      run_id: context.run_id,
      answer_ids: ["approved-answer"],
      destination_binding_id: null,
      destination_binding_revision: null,
    };
    const approval = {
      ...preview,
      authorization: grant("a".repeat(64)).request,
    };
    await c.listApplicationAuthorities("app /x");
    await c.previewApplicationAuthority("app /x", preview);
    await c.approveApplicationAuthority("app /x", approval);
    await c.listApplicationAuthoritySteps("app /x", "grant /x");
    await c.revokeApplicationAuthority("app /x", "grant /x", 2);
    await c.runApplicationAuthority("app /x", "grant /x", 2);
    const paths = fetcher.mock.calls.map((call) => call[0]);
    expect(paths).toEqual([
      "http://127.0.0.1:9999/applications/app%20%2Fx/authority",
      "http://127.0.0.1:9999/applications/app%20%2Fx/authority/preview",
      "http://127.0.0.1:9999/applications/app%20%2Fx/authority",
      "http://127.0.0.1:9999/applications/app%20%2Fx/authority/grant%20%2Fx/steps",
      "http://127.0.0.1:9999/applications/app%20%2Fx/authority/grant%20%2Fx/revoke",
      "http://127.0.0.1:9999/applications/app%20%2Fx/authority/grant%20%2Fx/run",
    ]);
    expect(JSON.parse(fetcher.mock.calls[1]![1].body)).toEqual(preview);
    expect(JSON.parse(fetcher.mock.calls[2]![1].body)).toEqual(approval);
    expect(JSON.parse(fetcher.mock.calls[4]![1].body)).toEqual({
      expected_revision: 2,
    });
    expect(JSON.parse(fetcher.mock.calls[5]![1].body)).toEqual({
      expected_revision: 2,
    });
    expect(fetcher.mock.calls[5]![1].headers["X-Job-Apply-Pro-Token"]).toBe(
      "synthetic-token",
    );
  });
  it("does not retry failed effect requests", async () => {
    const fetcher = vi.fn().mockRejectedValue(Error("network outcome unknown"));
    vi.stubGlobal("fetch", fetcher);
    const c = new BackendClient("http://127.0.0.1:9999", "synthetic-token");
    await expect(
      c.runApplicationAuthority("app", "grant", 1),
    ).rejects.toThrow();
    expect(fetcher).toHaveBeenCalledOnce();
  });
});
