import { randomUUID } from "node:crypto";
import {
  lstatSync,
  readFileSync,
  writeFileSync,
  renameSync,
  unlinkSync,
} from "node:fs";
import { join } from "node:path";
import { runtimeProviders } from "@job-apply-pro/contracts";
import type {
  RuntimeCapabilities,
  RuntimeCapabilityRecord,
  RuntimeCapabilityState,
  RuntimeCapabilityUpdate,
  RuntimeProvider,
} from "@job-apply-pro/contracts";

export const disabledCapabilities = (): RuntimeCapabilities => ({
  browser_enabled: false,
  field_execution_enabled: false,
  submission_review_enabled: false,
  providers: [],
});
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
    throw new TypeError("Invalid runtime capability configuration.");
  return value as Record<string, unknown>;
}
function revision(value: unknown): number {
  if (
    typeof value !== "number" ||
    !Number.isSafeInteger(value) ||
    value < 0 ||
    value >= Number.MAX_SAFE_INTEGER
  )
    throw new TypeError("Invalid runtime configuration revision.");
  return value;
}
export function validateCapabilities(value: unknown): RuntimeCapabilities {
  const c = record(value, [
    "browser_enabled",
    "field_execution_enabled",
    "submission_review_enabled",
    "providers",
  ]);
  if (
    [
      c.browser_enabled,
      c.field_execution_enabled,
      c.submission_review_enabled,
    ].some((v) => typeof v !== "boolean") ||
    !Array.isArray(c.providers) ||
    c.providers.length > runtimeProviders.length ||
    new Set(c.providers).size !== c.providers.length ||
    c.providers.some((v) => !runtimeProviders.includes(v as RuntimeProvider))
  )
    throw new TypeError("Invalid runtime capability selection.");
  if (
    (!c.browser_enabled &&
      (c.field_execution_enabled ||
        c.submission_review_enabled ||
        c.providers.length)) ||
    (c.browser_enabled && !c.providers.length) ||
    (c.submission_review_enabled && !c.field_execution_enabled)
  )
    throw new TypeError(
      "Choose browser providers before enabling reviewed form actions.",
    );
  return {
    browser_enabled: c.browser_enabled as boolean,
    field_execution_enabled: c.field_execution_enabled as boolean,
    submission_review_enabled: c.submission_review_enabled as boolean,
    providers: runtimeProviders.filter((p) =>
      (c.providers as unknown[]).includes(p),
    ),
  };
}
export function validateCapabilityUpdate(
  value: unknown,
): RuntimeCapabilityUpdate {
  const c = record(value, ["expected_revision", "capabilities"]);
  return {
    expected_revision: revision(c.expected_revision),
    capabilities: validateCapabilities(c.capabilities),
  };
}
export function capabilityEnvironment(
  value: RuntimeCapabilities,
): NodeJS.ProcessEnv {
  const c = validateCapabilities(value);
  return {
    JAP_AUTOMATION_ENABLED: String(c.browser_enabled),
    JAP_SUPERVISED_PORTAL_ENABLED: String(c.browser_enabled),
    JAP_SUPERVISED_FIELD_EXECUTION_ENABLED: String(c.field_execution_enabled),
    JAP_SUPERVISED_PORTAL_SUBMISSION_ENABLED: String(
      c.submission_review_enabled,
    ),
    JAP_SUPERVISED_PORTAL_ALLOWLIST: c.providers.join(","),
    JAP_BROWSER_HEADLESS: "false",
  };
}
export class RuntimeCapabilityStore {
  private readonly path: string;
  constructor(dataRoot: string) {
    this.path = join(dataRoot, "runtime-capabilities.json");
  }
  read(): RuntimeCapabilityRecord {
    try {
      const info = lstatSync(this.path);
      if (!info.isFile() || info.isSymbolicLink() || info.size > 4096)
        throw new Error("invalid");
      const raw = record(JSON.parse(readFileSync(this.path, "utf8")), [
        "schema_version",
        "revision",
        "capabilities",
      ]);
      if (raw.schema_version !== 1 || revision(raw.revision) === 0)
        throw new Error("invalid");
      return {
        schema_version: 1,
        revision: raw.revision as number,
        capabilities: validateCapabilities(raw.capabilities),
      };
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code === "ENOENT")
        return {
          schema_version: 1,
          revision: 0,
          capabilities: disabledCapabilities(),
        };
      throw new Error(
        "Runtime capability settings are unreadable or invalid. They were not changed; browser capabilities remain unavailable until this file is repaired.",
      );
    }
  }
  state(active: RuntimeCapabilities): RuntimeCapabilityState {
    const saved = this.read();
    const current = validateCapabilities(active);
    return {
      active: current,
      saved,
      restart_required:
        JSON.stringify(current) !== JSON.stringify(saved.capabilities),
    };
  }
  save(input: RuntimeCapabilityUpdate): RuntimeCapabilityRecord {
    const command = validateCapabilityUpdate(input);
    const prior = this.read();
    if (prior.revision !== command.expected_revision)
      throw new Error("Runtime settings changed. Reload and review again.");
    const next: RuntimeCapabilityRecord = {
      schema_version: 1,
      revision: prior.revision + 1,
      capabilities: command.capabilities,
    };
    const temporary = `${this.path}.${randomUUID()}.tmp`;
    let writeFailed = false;
    let writeError: unknown;
    try {
      writeFileSync(temporary, JSON.stringify(next) + "\n", {
        encoding: "utf8",
        flag: "wx",
        mode: 0o600,
      });
      if (JSON.stringify(this.read()) !== JSON.stringify(prior))
        throw new Error("Runtime settings changed during save.");
      renameSync(temporary, this.path);
    } catch (error) {
      writeFailed = true;
      writeError = error;
    }
    try {
      unlinkSync(temporary);
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== "ENOENT") {
        if (writeFailed)
          throw new AggregateError(
            [writeError, error],
            "Runtime settings save and temporary-file cleanup failed.",
          );
        throw error;
      }
    }
    if (writeFailed) throw writeError;
    return next;
  }
}
