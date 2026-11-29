# Dependency security maintenance

The desktop uses Electron 43.5.0. The workspace keeps security overrides within
each dependency's existing major line. Keep pnpm-workspace.yaml and
pnpm-lock.yaml together and install with the pinned pnpm and Node versions.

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
