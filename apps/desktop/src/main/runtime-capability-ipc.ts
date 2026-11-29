import { BrowserWindow, dialog, ipcMain } from "electron";
import type { RuntimeCapabilities } from "@job-apply-pro/contracts";
import { assertPlanningSender } from "./application-planning-ipc.js";
import {
  RuntimeCapabilityStore,
  validateCapabilities,
  validateCapabilityUpdate,
} from "./runtime-capabilities.js";

export function registerRuntimeCapabilityIpc(
  store: RuntimeCapabilityStore,
  active: RuntimeCapabilities,
): void {
  const startup = validateCapabilities(active);
  let pending: { sender: number; cancelled: boolean } | null = null;
  ipcMain.handle("runtime-capabilities:get", (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    if (args.length)
      throw new TypeError("Unexpected runtime settings arguments.");
    return store.state(startup);
  });
  ipcMain.handle("runtime-capabilities:cancel", (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    if (args.length)
      throw new TypeError("Unexpected runtime settings arguments.");
    if (pending?.sender === event.sender.id) pending.cancelled = true;
  });
  ipcMain.handle(
    "runtime-capabilities:save",
    async (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      if (args.length !== 1)
        throw new TypeError("Invalid runtime settings arguments.");
      const command = validateCapabilityUpdate(args[0]);
      if (pending)
        throw new Error("Finish the open runtime settings review first.");
      if (store.read().revision !== command.expected_revision)
        throw new Error("Runtime settings changed. Reload and review again.");
      const token = { sender: event.sender.id, cancelled: false };
      pending = token;
      try {
        const c = command.capabilities;
        const decision = await dialog.showMessageBox(
          BrowserWindow.fromWebContents(event.sender)!,
          {
            type: "warning",
            title: "Review next-start browser capabilities",
            message: "Save these capabilities for the next app start?",
            detail: `Browser/search runs: ${c.browser_enabled ? "Enabled" : "Disabled"}\nProviders: ${c.providers.join(", ") || "None"}\nReviewed fields, immutable resume uploads and non-final Next: ${c.field_execution_enabled ? "Enabled" : "Disabled"}\nSeparate final-submission review: ${c.submission_review_enabled ? "Enabled" : "Disabled"}\n\nThis only enables app capabilities. It does not sign in, share candidate data, grant application authority or submit an application. Exact account, source, answer, document and application reviews still apply. Unknown controls, login, challenges and uncertain outcomes still stop execution. Final submission always requires its separate exact review.\n\nThe current backend and running operations will NOT change. Pause current runs if needed, then close and reopen the app normally to apply these settings. Disabling a saved capability does not stop an action already running.`,
            buttons: ["Cancel", "Save for next start"],
            defaultId: 0,
            cancelId: 0,
            noLink: true,
          },
        );
        if (decision.response !== 1 || token.cancelled) return null;
        assertPlanningSender(event);
        store.save(command);
        return store.state(startup);
      } finally {
        if (pending === token) pending = null;
      }
    },
  );
}
