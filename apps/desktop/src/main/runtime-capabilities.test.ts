import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import * as fs from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, expect, it, vi } from "vitest";
import {
  RuntimeCapabilityStore,
  capabilityEnvironment,
  disabledCapabilities,
  validateCapabilities,
  validateCapabilityUpdate,
} from "./runtime-capabilities.js";
const roots: string[] = [];
function fixture() {
  const root = mkdtempSync(join(tmpdir(), "jap-capabilities-test-"));
  roots.push(root);
  return {
    root,
    store: new RuntimeCapabilityStore(root),
    path: join(root, "runtime-capabilities.json"),
  };
}
afterEach(() => {
  vi.restoreAllMocks();
  for (const root of roots.splice(0))
    rmSync(root, { recursive: true, force: true });
});
const enabled = () => ({
  browser_enabled: true,
  field_execution_enabled: true,
  submission_review_enabled: false,
  providers: ["LINKEDIN" as const],
});
it("defaults off and does not create any settings file on read", () => {
  const { store, path } = fixture();
  expect(store.read()).toEqual({
    schema_version: 1,
    revision: 0,
    capabilities: disabledCapabilities(),
  });
  expect(() => readFileSync(path)).toThrow();
  expect(store.state(disabledCapabilities()).restart_required).toBe(false);
});
it("saves only versioned capabilities and distinguishes immutable running state", () => {
  const { store, path } = fixture();
  const active = disabledCapabilities();
  const saved = store.save({ expected_revision: 0, capabilities: enabled() });
  expect(saved.revision).toBe(1);
  expect(JSON.parse(readFileSync(path, "utf8"))).toEqual(saved);
  expect(store.state(active)).toEqual({
    active,
    saved,
    restart_required: true,
  });
  expect(store.state(enabled()).restart_required).toBe(false);
  expect(active.browser_enabled).toBe(false);
});
it("fences stale revisions without changing the file", () => {
  const { store, path } = fixture();
  store.save({ expected_revision: 0, capabilities: enabled() });
  const before = readFileSync(path, "utf8");
  expect(() =>
    store.save({ expected_revision: 0, capabilities: disabledCapabilities() }),
  ).toThrow(/changed/);
  expect(readFileSync(path, "utf8")).toBe(before);
});
it("preserves prior settings and cleans temporary output after a competing revision", () => {
  const { store, path, root } = fixture();
  const prior = store.save({ expected_revision: 0, capabilities: enabled() });
  const before = readFileSync(path, "utf8");
  vi.spyOn(store, "read")
    .mockReturnValueOnce(prior)
    .mockReturnValueOnce({ ...prior, revision: 2 });
  expect(() =>
    store.save({ expected_revision: 1, capabilities: disabledCapabilities() }),
  ).toThrow("Runtime settings changed during save.");
  expect(readFileSync(path, "utf8")).toBe(before);
  expect(fs.readdirSync(root)).toEqual(["runtime-capabilities.json"]);
});
it("retains both save and cleanup failures without masking either error", () => {
  const { store, path, root } = fixture();
  const prior = store.save({ expected_revision: 0, capabilities: enabled() });
  const before = readFileSync(path, "utf8");
  vi.spyOn(store, "read")
    .mockReturnValueOnce(prior)
    .mockImplementationOnce(() => {
      const name = fs.readdirSync(root).find((name) => name.endsWith(".tmp"));
      expect(name).toBeDefined();
      const temporary = join(root, name!);
      fs.unlinkSync(temporary);
      fs.mkdirSync(temporary);
      return { ...prior, revision: 2 };
    });
  let actual: unknown;
  try {
    store.save({ expected_revision: 1, capabilities: disabledCapabilities() });
  } catch (error) {
    actual = error;
  }
  expect(actual).toBeInstanceOf(AggregateError);
  expect((actual as AggregateError).errors).toHaveLength(2);
  expect((actual as AggregateError).errors[0]).toEqual(
    new Error("Runtime settings changed during save."),
  );
  expect((actual as AggregateError).errors[1]).toHaveProperty("code");
  expect(readFileSync(path, "utf8")).toBe(before);
});
it.each([
  "not json",
  "{}",
  JSON.stringify({ schema_version: 2, revision: 1, capabilities: enabled() }),
  JSON.stringify({ schema_version: 1, revision: 0, capabilities: enabled() }),
  "x".repeat(4097),
])("fails closed on malformed existing settings", (bad) => {
  const { store, path } = fixture();
  writeFileSync(path, bad);
  expect(() => store.read()).toThrow(/unreadable or invalid/);
  expect(() =>
    store.save({ expected_revision: 0, capabilities: disabledCapabilities() }),
  ).toThrow();
  expect(readFileSync(path, "utf8")).toBe(bad);
});
it.each([
  { ...enabled(), providers: ["ANY"] },
  { ...enabled(), providers: ["LINKEDIN", "LINKEDIN"] },
  { ...enabled(), providers: [] },
  { ...enabled(), browser_enabled: false },
  {
    ...enabled(),
    submission_review_enabled: true,
    field_execution_enabled: false,
  },
  { ...enabled(), browser_enabled: "true" },
  { ...enabled(), secret: "not-accepted" },
  null,
])("rejects unsupported flags, scopes and inconsistent permissions", (value) =>
  expect(() => validateCapabilities(value)).toThrow(),
);
it.each([
  { expected_revision: -1, capabilities: enabled() },
  { expected_revision: 0, capabilities: enabled(), approved: true },
  { expected_revision: 0.1, capabilities: enabled() },
])("rejects malformed revision commands", (v) =>
  expect(() => validateCapabilityUpdate(v)).toThrow(),
);
it("creates exact non-secret visible-browser environment overrides", () => {
  expect(capabilityEnvironment(enabled())).toEqual({
    JAP_AUTOMATION_ENABLED: "true",
    JAP_SUPERVISED_PORTAL_ENABLED: "true",
    JAP_SUPERVISED_FIELD_EXECUTION_ENABLED: "true",
    JAP_SUPERVISED_PORTAL_SUBMISSION_ENABLED: "false",
    JAP_SUPERVISED_PORTAL_ALLOWLIST: "LINKEDIN",
    JAP_BROWSER_HEADLESS: "false",
  });
  expect(
    capabilityEnvironment(disabledCapabilities())
      .JAP_SUPERVISED_PORTAL_ALLOWLIST,
  ).toBe("");
});
it("returns detached canonical selections", () => {
  const value = enabled();
  const result = validateCapabilities(value);
  value.providers.length = 0;
  expect(result.providers).toEqual(["LINKEDIN"]);
});
