import { BrowserWindow, ipcMain, type IpcMainInvokeEvent } from "electron";
import type { BackendClient } from "./backend-client.js";

export function assertPlanningSender(event: IpcMainInvokeEvent): void {
  const owner = BrowserWindow.fromWebContents(event.sender);
  if (
    !owner ||
    owner.isDestroyed() ||
    event.sender.isDestroyed() ||
    !event.senderFrame ||
    event.senderFrame !== event.sender.mainFrame
  ) {
    throw new Error("Application planning requires the desktop main frame.");
  }
}
function text(value: unknown, pattern: RegExp): string {
  if (
    typeof value !== "string" ||
    value !== value.trim() ||
    [...value].some((character) => {
      const code = character.charCodeAt(0);
      return code < 32 || (code >= 127 && code <= 159);
    }) ||
    !pattern.test(value)
  )
    throw new TypeError("Invalid application planning request.");
  return value;
}
const uuid =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const fingerprint = /^[a-f0-9]{32}$/;
const control = /^[^\s]{1,200}$/;
export function registerApplicationPlanningIpc(
  client: Pick<
    BackendClient,
    | "previewApplicationRoute"
    | "previewFullApplication"
    | "reviewBoardAssessment"
  >,
): void {
  ipcMain.handle(
    "portals:review-board-assessment",
    (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      if (args.length !== 1)
        throw new TypeError("Invalid application planning request.");
      return client.reviewBoardAssessment(text(args[0], uuid));
    },
  );
  ipcMain.handle(
    "portals:preview-application-route",
    (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      if (args.length !== 3)
        throw new TypeError("Invalid application planning request.");
      return client.previewApplicationRoute(
        text(args[0], uuid),
        text(args[1], control),
        text(args[2], fingerprint),
      );
    },
  );
  ipcMain.handle(
    "portals:preview-full-application",
    (event, ...args: unknown[]) => {
      assertPlanningSender(event);
      if (args.length !== 2)
        throw new TypeError("Invalid application planning request.");
      return client.previewFullApplication(
        text(args[0], uuid),
        text(args[1], fingerprint),
      );
    },
  );
}
