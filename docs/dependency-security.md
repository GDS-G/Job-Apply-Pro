# Dependency security maintenance

The private alpha uses Electron 43.9.2, electron-builder 26.18.0, Vite 7.3.8,
and Vitest 4.1.12. Keep pnpm-workspace.yaml and pnpm-lock.yaml together and install
with the pinned pnpm and Node 24 versions.

## v0.85 security maintenance

The initial current-branch npm audit reported 69 advisories: one critical, 37 high,
25 moderate and six low. Direct same-major maintenance updates and transitive
security overrides reduce that to one moderate advisory, with no high or critical
findings. Vite, Electron, Vitest, fast-uri, undici and cross-spawn use published
fixed releases. No audit exclusion or severity suppression is configured.

The latest compatible electron-builder still requested tar 7, ASAR 3 and
minimatch 10. Published fixes required tar 8.1.7, @electron/asar 4.3.4 and
minimatch 11.0.12, with glob 14.0.9 under ASAR. These cross-major transitive
overrides are deliberately qualified against the installed builder APIs:
synthetic tar creation through the builder's actual archive extractor, ASAR
creation/listing/extraction, and the builder's real file inclusion/exclusion
filter. All seven dependency-security tests pass. The complete Windows package
must also pass its release gates after these changes.

One remaining development-only advisory is
[GHSA-c6wh-w8c3-cv3g](https://github.com/advisories/GHSA-c6wh-w8c3-cv3g)
on glob 7.2.3 through
`electron-builder-squirrel-windows -> electron-winstaller -> temp -> rimraf@2`.
The Windows private alpha targets NSIS, not Squirrel. This dependency is not
included in the application's production dependencies. It remains visible in
the full audit. A global glob 14 override is not applied because rimraf 2 uses
glob 7's callback API; replacing it would be an unqualified API break. Follow up
with an upstream removal/update or a separately tested compatibility change.

Python application minimums advance to Pillow 13 and pypdf 6.21.4. Pillow 13
contains the published image-decoder security fixes that are not available in
the former `<13` range. The build environment also updates certifi, filelock,
msgpack, setuptools and urllib3. `pip check` passes and `pip-audit` reports no
known vulnerabilities; its only skipped package is the unpublished local
`job-apply-pro-backend==0.85.0a1`. The environment versions used for this audit
are certifi 2026.11.20, filelock 4.4.2, msgpack 1.2.4, Pillow 13.0.0,
pypdf 6.21.4, setuptools 84.2.1 and urllib3 2.8.0. This is an installed-environment
audit, not a Python lockfile or a claim that future arbitrary dependency
resolution has been qualified.

## Temporary sprintf-js patch

The optional electron-builder proxy path currently depends on:

    electron-builder -> app-builder-lib -> @electron/get@3 -> global-agent -> roarr -> sprintf-js@1.1.3

[GHSA-hp3w-g68c-fv3c](https://github.com/advisories/GHSA-hp3w-g68c-fv3c)
reports that excessive numeric precision reaches native number formatters and
raises an uncaught RangeError. No published patched version was verified when
this mitigation was added. Do not replace @electron/get with a different major
without qualifying its downloader API.

The native pnpm patch at patches/sprintf-js@1.1.3.patch clamps e and f
precision to 0–100, g precision to 1–100, and each placeholder's requested width
to 65,536. Captured zero precision remains a string so %.0f and %.0e retain
their existing behavior. Ordinary valid formatting is preserved; invalid
precision now produces bounded output and excessive width is capped.

This patch bounds individual precision and padding operations. It does not bound
aggregate output, argument size, format length, or the format cache, and is not
a general defense for executing arbitrary untrusted format strings.

Run pnpm dependency:security:test after a frozen install. This exercises the
actual installed dependency reached through electron-builder, including normal
formatting, adversarial native bounds, and Roarr integration. The security
workflow runs it before the existing high-severity audit gate. No advisory
suppression is configured: a raw audit can continue to identify the published
1.1.3 version even while its installed source carries the verified local patch.

When a compatible upstream fix is published, replace this patch with that
release, rerun the regression and normal build/package checks, then remove the
temporary patch only after verifying the installed dependency path.
