import { ipcMain } from "electron";

import type { BackendClient } from "./backend-client.js";

export function registerCandidateProfilesIpc(
  client: Pick<BackendClient, "listCandidates">,
): void {
  ipcMain.handle("workbench:list-candidates", () => client.listCandidates());
}
