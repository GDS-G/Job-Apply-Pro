/**
 * Regression for the actual installed optional electron-builder proxy logger.
 * Run from the repository root with Node 24:
 *   node --test scripts/test_sprintf_security.mjs
 * This bounds individual padding/precision operations only. It does not claim
 * to bound aggregate output, argument size, format length, or the format cache.
 */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import {
  lstatSync,
  mkdtempSync,
  mkdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";
import test from "node:test";

const repositoryRoot = process.cwd();
const desktopRequire = createRequire(
  path.join(repositoryRoot, "apps", "desktop", "package.json"),
);

function dependency(parentRequire, name) {
  const manifestPath = parentRequire.resolve(`${name}/package.json`);
  const manifest = JSON.parse(readFileSync(manifestPath, "utf8"));
  assert.equal(manifest.name, name);
  return { manifest, require: createRequire(manifestPath) };
}

// Follow the installed dependency edges rather than selecting an arbitrary
// sprintf copy from the pnpm store or forcing an incompatible get major.
const builder = dependency(desktopRequire, "electron-builder");
const appBuilder = dependency(builder.require, "app-builder-lib");
const electronGet = dependency(appBuilder.require, "@electron/get");
const globalAgent = dependency(electronGet.require, "global-agent");
const roarr = dependency(globalAgent.require, "roarr");
const sprintfPackage = dependency(roarr.require, "sprintf-js");
const sprintfEntry = roarr.require.resolve("sprintf-js");
const { sprintf, vsprintf } = roarr.require("sprintf-js");

/** Stop a regression before native code can allocate unbounded padding. */
function withNativeBounds(operation) {
  const originals = new Map();
  const calls = [];
  for (const name of ["toFixed", "toExponential", "toPrecision"]) {
    const original = Number.prototype[name];
    originals.set(name, original);
    Number.prototype[name] = function (count) {
      if (count !== undefined) {
        const numeric = Number(count);
        assert.ok(
          Number.isInteger(numeric) &&
            numeric >= (name === "toPrecision" ? 1 : 0) &&
            numeric <= 100,
          `unsafe native ${name} precision`,
        );
      }
      calls.push(name);
      return original.call(this, count);
    };
  }
  const originalRepeat = String.prototype.repeat;
  String.prototype.repeat = function (count) {
    assert.ok(
      Number.isInteger(Number(count)) &&
        Number(count) >= 0 &&
        Number(count) <= 65536,
      "unsafe native padding count",
    );
    calls.push("repeat");
    return originalRepeat.call(this, count);
  };
  try {
    return operation(calls);
  } finally {
    for (const [name, original] of originals) Number.prototype[name] = original;
    String.prototype.repeat = originalRepeat;
  }
}

test("resolves and identifies the actual installed builder proxy dependency", (t) => {
  assert.equal(process.versions.node.split(".")[0], "24");
  assert.equal(electronGet.manifest.version.split(".")[0], "3");
  assert.equal(sprintfPackage.manifest.version, "1.1.3");
  assert.equal(sprintfPackage.manifest.main, "src/sprintf.js");
  t.diagnostic(
    [builder, appBuilder, electronGet, globalAgent, roarr, sprintfPackage]
      .map(({ manifest }) => `${manifest.name}@${manifest.version}`)
      .join(" -> "),
  );
  t.diagnostic(
    `installed main: ${path.relative(repositoryRoot, sprintfEntry)}`,
  );
  t.diagnostic(
    `installed main sha256: ${createHash("sha256").update(readFileSync(sprintfEntry)).digest("hex")}`,
  );
});

test("ordinary formats retain fixed expected formatting and exports", () => {
  const cases = [
    ["%s", ["ready"], "ready"],
    ["%.0f", [1.6], "2"],
    ["%.0e", [1.6], "2e+0"],
    ["%.2f", [1.25], "1.25"],
    ["%.2g", [12.5], "13"],
    ["%e", [1.25], "1.25e+0"],
    ["%+08.2f", [-1.25], "-0001.25"],
    ["%08d", [42], "00000042"],
    ["%-8s", ["x"], "x       "],
    ["%'_8s", ["x"], "_______x"],
    ["%2$s %1$d", [7, "job"], "job 7"],
    ["%(job.title)s", [{ job: { title: "Engineer" } }], "Engineer"],
    ["%(jobs[1].title)s", [{ jobs: [{ title: "A" }, { title: "B" }] }], "B"],
    ["%d %i", [12.6, -12.6], "12 -12"],
    [
      "%b %c %o %u %x %X",
      [5, 65, 8, -1, 255, 255],
      "101 A 10 4294967295 ff FF",
    ],
    ["%s %t %T %v", ["text", false, [], "value"], "text false array value"],
    ["%2j", [{ a: 1 }], '{\n  "a": 1\n}'],
    ["%% %s", ["done"], "% done"],
    ["%.150s", ["x".repeat(200)], "x".repeat(150)],
    ["%.100f", [1.25], `1.25${"0".repeat(98)}`],
  ];
  for (const [format, args, expected] of cases) {
    assert.equal(sprintf(format, ...args), expected, format);
    assert.equal(vsprintf(format, args), expected, format);
  }
});

test("adversarial numeric precision reaches native methods only within limits", () => {
  const digits = ["101", "99999999999999999999", "9".repeat(10000)];
  withNativeBounds((calls) => {
    for (const precision of digits) {
      assert.equal(sprintf(`%.${precision}f`, 1.25), `1.25${"0".repeat(98)}`);
      assert.equal(
        sprintf(`%.${precision}e`, 1.25),
        `1.25${"0".repeat(98)}e+0`,
      );
      assert.equal(sprintf(`%.${precision}g`, 1.25), "1.25");
    }
    assert.equal(sprintf("%.0g", 12.5), "10");
    // Repeat the same parsed format to exercise the installed cache-hit path.
    assert.equal(sprintf("%.101f", 1.25), `1.25${"0".repeat(98)}`);
    assert.ok(
      calls.includes("toFixed") &&
        calls.includes("toExponential") &&
        calls.includes("toPrecision"),
    );
  });
});

test("adversarial widths cap each padding request without unpatched OOM probes", () => {
  const widths = ["65536", "65537", "99999999999999999999", "9".repeat(10000)];
  withNativeBounds((calls) => {
    for (const width of widths) {
      assert.equal(sprintf(`%${width}s`, "x"), `${" ".repeat(65535)}x`);
      assert.equal(sprintf(`%-${width}s`, "x"), `x${" ".repeat(65535)}`);
    }
    assert.equal(sprintf("%099999999999s", "x"), `${"0".repeat(65535)}x`);
    assert.equal(
      sprintf("%999999999999j", { a: 1 }),
      `{\n${" ".repeat(10)}"a": 1\n}`,
    );
    assert.ok(calls.includes("repeat"));
  });
});

test("the installed Roarr logger factory uses the installed patched formatter", () => {
  // Initialize Roarr's own process-local state, then capture messages directly.
  // No proxy bootstrap, downloader, network request or installed-source injection.
  globalAgent.require("roarr");
  const factoryEntry = roarr.require.resolve(
    "./dist/factories/createLogger.js",
  );
  const factoryRequire = createRequire(factoryEntry);
  assert.equal(factoryRequire.resolve("sprintf-js"), sprintfEntry);
  const { default: createLogger } = roarr.require(factoryEntry);
  const messages = [];
  const log = createLogger((message) => messages.push(message), {
    component: "proxy",
  });
  withNativeBounds(() => {
    log("status %d %s", 200, "ok");
    log({ request: 1 }, "precision %.999999f", 1.25);
    log("width %999999999999s", "x");
    log("literal %.999999f");
  });
  assert.equal(messages[0].message, "status 200 ok");
  assert.equal(messages[1].message, `precision 1.25${"0".repeat(98)}`);
  assert.equal(messages[1].context.component, "proxy");
  assert.equal(messages[1].context.request, 1);
  assert.equal(messages[2].message, `width ${" ".repeat(65535)}x`);
  assert.equal(messages[3].message, "literal %.999999f");
});

test("the installed builder archive extractor accepts the secured tar API", async () => {
  const tar = appBuilder.require("tar");
  const { extractArchive } = appBuilder.require("./out/util/electronGet.js");
  const testRoot = mkdtempSync(path.join(tmpdir(), "jap-builder-tar-"));
  try {
    mkdirSync(path.join(testRoot, "source", "payload"), { recursive: true });
    writeFileSync(
      path.join(testRoot, "source", "payload", "fixture.txt"),
      "archive fixture",
    );
    const archive = path.join(testRoot, "fixture.tar.gz");
    await tar.create(
      { cwd: path.join(testRoot, "source"), file: archive, gzip: true },
      ["payload"],
    );
    await extractArchive(archive, path.join(testRoot, "extracted"));
    assert.equal(
      readFileSync(path.join(testRoot, "extracted", "fixture.txt"), "utf8"),
      "archive fixture",
    );
  } finally {
    rmSync(testRoot, { recursive: true, force: true });
  }
});

test("the installed builder ASAR and matcher APIs preserve package inclusion", async () => {
  const { createPackage, extractFile, listPackage } = await import(
    pathToFileURL(appBuilder.require.resolve("@electron/asar")).href
  );
  const { FileMatcher } = appBuilder.require("./out/fileMatcher.js");
  const testRoot = mkdtempSync(path.join(tmpdir(), "jap-builder-asar-"));
  try {
    const source = path.join(testRoot, "source");
    mkdirSync(source);
    writeFileSync(
      path.join(source, "package.json"),
      '{"name":"synthetic-fixture"}',
    );
    writeFileSync(path.join(source, "index.js"), "export const ready = true;");
    const archive = path.join(testRoot, "app.asar");
    await createPackage(source, archive);
    assert.equal(
      extractFile(archive, "index.js").toString(),
      "export const ready = true;",
    );
    assert.ok(listPackage(archive).some((value) => value.endsWith("index.js")));
    const matcher = new FileMatcher(source, testRoot, (value) => value, [
      "**/*",
      "!**/*.secret",
    ]);
    const include = matcher.createFilter();
    const included = path.join(source, "index.js");
    const excluded = path.join(source, "token.secret");
    writeFileSync(excluded, "synthetic exclusion");
    assert.equal(include(included, lstatSync(included)), true);
    assert.equal(include(excluded, lstatSync(excluded)), false);
  } finally {
    rmSync(testRoot, { recursive: true, force: true });
  }
});
