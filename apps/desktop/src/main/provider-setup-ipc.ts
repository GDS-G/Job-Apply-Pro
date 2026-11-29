import { createHash } from "node:crypto";
import { BrowserWindow, dialog, ipcMain } from "electron";
import type { ProviderSetupApi, SetupProvider } from "@job-apply-pro/contracts";
import { assertPlanningSender } from "./application-planning-ipc.js";
const generations = new Map<number, number>();
export function invalidateProviderSetupReview(sender: number): void {
  generations.set(sender, (generations.get(sender) ?? 0) + 1);
}
function id(value: unknown): string {
  if (
    typeof value !== "string" ||
    !/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(
      value,
    )
  )
    throw new TypeError("Invalid provider setup identity.");
  return value;
}
function provider(value: unknown): SetupProvider {
  if (
    typeof value !== "string" ||
    ![
      "linkedin",
      "indeed",
      "dice",
      "careerbuilder",
      "monster",
      "glassdoor",
      "ziprecruiter",
    ].includes(value)
  )
    throw new TypeError("Invalid provider.");
  return value as SetupProvider;
}
export function registerProviderSetupIpc(client: ProviderSetupApi): void {
  const pending = new Set<number>();
  ipcMain.handle("provider-setup:cancel", (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    if (args.length !== 1)
      throw new TypeError("Invalid provider setup request.");
    id(args[0]);
    invalidateProviderSetupReview(event.sender.id);
  });
  ipcMain.handle("provider-setup:list", (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    if (args.length !== 2)
      throw new TypeError("Invalid provider setup request.");
    return client.listProviderSetupSessions(id(args[0]), provider(args[1]));
  });
  ipcMain.handle("provider-setup:close", (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    if (args.length !== 2)
      throw new TypeError("Invalid provider setup request.");
    invalidateProviderSetupReview(event.sender.id);
    return client.closeProviderSetup(id(args[0]), id(args[1]));
  });
  ipcMain.handle("provider-setup:open", async (event, ...args: unknown[]) => {
    assertPlanningSender(event);
    if (args.length !== 2)
      throw new TypeError("Invalid provider setup request.");
    const candidate = id(args[0]),
      selected = provider(args[1]),
      sender = event.sender.id;
    if (pending.has(sender))
      throw new Error("Provider sign-in review is already pending.");
    pending.add(sender);
    const generation = generations.get(sender) ?? 0;
    const check = () => {
      assertPlanningSender(event);
      if ((generations.get(sender) ?? 0) !== generation)
        throw new Error("Provider review cancelled or candidate changed.");
    };
    try {
      const preview = structuredClone(
        await client.previewProviderSetup(candidate, selected),
      );
      check();
      id(preview.id);
      id(preview.scope.browser_session_id);
      const profileName = `provider-${selected}-${createHash("sha256").update(`provider-setup:${candidate}:${selected}`).digest("hex").slice(0, 32)}`;
      const origins = [
        `https://www.${selected}.com`,
        `https://${selected}.com`,
      ];
      if (
        preview.scope.profile_id !== candidate ||
        preview.scope.provider !== selected ||
        preview.profile_name !== profileName ||
        preview.start_url !== `${origins[0]}/` ||
        preview.allowed_origins.length !== 2 ||
        !origins.every((o) => preview.allowed_origins.includes(o)) ||
        !/^[a-f0-9]{64}$/.test(preview.review_fingerprint) ||
        !(Date.parse(preview.expires_at) > Date.now())
      )
        throw new Error("Provider review scope changed.");
      const result = await dialog.showMessageBox(
        BrowserWindow.fromWebContents(event.sender)!,
        {
          type: "question",
          title: "Open manual provider sign-in?",
          message: `Sign in manually to ${selected} for candidate ${candidate}?`,
          detail: `Isolated profile: ${profileName}\nStart: ${preview.start_url}\nAllowed origins: ${origins.join(", ")}\n\nYou control this visible browser. Login cookies remain in this isolated profile for later reviewed searches. The app does not capture your password or verify account identity. No application is created and no automated action is allowed. External SSO and redirects outside these origins are blocked. Close the setup browser before configuring a saved search.`,
          buttons: ["Cancel", "Open manual sign-in"],
          defaultId: 0,
          cancelId: 0,
          noLink: true,
        },
      );
      check();
      if (result.response !== 1) return null;
      if (!(Date.parse(preview.expires_at) > Date.now()))
        throw new Error("Provider review expired.");
      const opened = await client.openProviderSetup(candidate, preview.id, {
        expected_review_fingerprint: preview.review_fingerprint,
        confirmation_phrase: "OPEN MANUAL PROVIDER SIGN IN",
      });
      if (
        opened.id !== preview.scope.browser_session_id ||
        opened.workflow_id !== `provider-setup:${candidate}:${selected}` ||
        opened.profile_name !== profileName
      )
        throw new Error(
          "Provider launch receipt changed. Inspect sessions before retrying.",
        );
      return opened;
    } finally {
      pending.delete(sender);
    }
  });
}
