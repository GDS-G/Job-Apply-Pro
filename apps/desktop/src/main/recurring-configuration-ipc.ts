import { ipcMain } from "electron";
import type {
  RecurringConfigurationApi,
  ScheduleUpdate,
  BudgetUpdate,
} from "@job-apply-pro/contracts";
export function registerRecurringConfigurationIpc(
  client: RecurringConfigurationApi,
): void {
  ipcMain.handle("recurring:get", (_event, profileId: string) =>
    client.getRecurringConfiguration(profileId),
  );
  ipcMain.handle(
    "recurring:schedule",
    (_event, profileId: string, command: ScheduleUpdate) =>
      client.saveRecurringSchedule(profileId, command),
  );
  ipcMain.handle(
    "recurring:budget",
    (_event, profileId: string, command: BudgetUpdate) =>
      client.saveRecurringBudget(profileId, command),
  );
}
