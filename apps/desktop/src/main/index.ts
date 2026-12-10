import { randomBytes } from "node:crypto";
import { existsSync } from "node:fs";
import { join, resolve } from "node:path";

import { app, BrowserWindow, dialog, Notification, shell } from "electron";

import { RuntimeCapabilityStore } from "./runtime-capabilities.js";
import { registerRuntimeCapabilityIpc } from "./runtime-capability-ipc.js";

import { BackendSupervisor } from "./backend-supervisor.js";
import { loadOrCreateMasterKey } from "./secret-store.js";
import {
  InstalledRecoveryError,
  INSTALLED_RECOVERY_MESSAGE,
  runInstalledRestoreRecovery,
} from "./restore-recovery-controller.js";
import { DesktopNotificationManager } from "./notification-manager.js";
import { FileNotificationStateStore } from "./notification-state-store.js";
import { registerWorkbenchIpc } from "./workbench-ipc.js";
import { UpdateManager } from "./update-manager.js";
import {
  assertRestoreAdmission,
  MISSING_MASTER_KEY_MESSAGE,
  MissingMasterKeyError,
  RESTORE_ADMISSION_MESSAGE,
  RestoreAdmissionError,
} from "./restore-admission.js";

const isDevelopment = !app.isPackaged;
// Acquire ownership before reading/creating the encryption key or opening the DB.
const hasSingleInstanceLock = app.requestSingleInstanceLock();
let quitAuthorized = false;
let quitInProgress = false;
let quitRequested = false;
let backendSupervisor: BackendSupervisor | null = null;
let updateManager: UpdateManager | null = null;
let notificationManager: DesktopNotificationManager | null = null;

if (!hasSingleInstanceLock) app.quit();

app.on("second-instance", () => {
  const window = BrowserWindow.getAllWindows()[0];
  if (!window) return;
  if (window.isMinimized()) window.restore();
  window.show();
  window.focus();
});

function createMainWindow(): BrowserWindow {
  const window = new BrowserWindow({
    width: 1440,
    height: 940,
    minWidth: 1100,
    minHeight: 720,
    show: false,
    backgroundColor: "#f5f7fb",
    titleBarStyle: "hidden",
    titleBarOverlay: {
      color: "#10182d",
      symbolColor: "#dbe5ff",
      height: 42,
    },
    webPreferences: {
      preload: join(__dirname, "../preload/index.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
    },
  });

  window.once("ready-to-show", () => window.show());

  window.webContents.on("preload-error", (_event, preloadPath, error) => {
    console.error(`Desktop preload failed at ${preloadPath}:`, error);
  });

  window.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("https://")) {
      void shell.openExternal(url);
    }
    return { action: "deny" };
  });

  window.webContents.on("will-navigate", (event, url) => {
    const rendererOrigin = process.env.ELECTRON_RENDERER_URL;
    if (!rendererOrigin || !url.startsWith(rendererOrigin)) {
      event.preventDefault();
    }
  });

  if (isDevelopment && process.env.ELECTRON_RENDERER_URL) {
    void window.loadURL(process.env.ELECTRON_RENDERER_URL);
  } else {
    void window.loadFile(join(__dirname, "../renderer/index.html"));
  }

  return window;
}

app
  .whenReady()
  .then(async () => {
    if (!hasSingleInstanceLock || quitRequested) return;
    app.setAppUserModelId("com.jobapplypro.desktop");
    const projectRoot = app.isPackaged
      ? process.resourcesPath
      : (process.env.JAP_PROJECT_ROOT ?? resolve(__dirname, "../../../.."));
    const apiToken =
      process.env.JAP_API_TOKEN ?? randomBytes(32).toString("base64url");
    const userDataPath = app.getPath("userData");
    const databasePath = join(userDataPath, "job-apply-pro.db").replaceAll(
      "\\",
      "/",
    );
    const databaseUrl = app.isPackaged
      ? `sqlite:///${databasePath}`
      : (process.env.JAP_DATABASE_URL ?? `sqlite:///${databasePath}`);
    const admission = { dataRoot: userDataPath, databaseUrl, projectRoot };
    // A packaged app with an active guard enters a terminal recovery-only
    // session. It never creates a key or constructs normal desktop services.
    const recoverIfBlocked = async (): Promise<boolean> => {
      try {
        assertRestoreAdmission(admission);
        return false;
      } catch (error) {
        if (!(error instanceof RestoreAdmissionError) || !app.isPackaged)
          throw error;
        await runInstalledRestoreRecovery({
          ...admission,
          resourcesPath: process.resourcesPath,
          masterKeyPath: join(userDataPath, "secrets", "master-key.bin"),
        });
        quitAuthorized = true;
        app.quit();
        return true;
      }
    };
    if (await recoverIfBlocked()) return;
    const masterKey =
      process.env.JAP_MASTER_KEY ??
      (await loadOrCreateMasterKey(
        join(userDataPath, "secrets", "master-key.bin"),
        admission,
      ));
    if (quitRequested) return;
    if (await recoverIfBlocked()) return;
    const runtimeCapabilityStore = new RuntimeCapabilityStore(userDataPath);
    const runtimeCapabilities = runtimeCapabilityStore.read().capabilities;
    backendSupervisor = new BackendSupervisor({
      capabilities: runtimeCapabilities,
      projectRoot,
      dataRoot: userDataPath,
      baseUrl: process.env.JAP_API_BASE_URL ?? "http://127.0.0.1:8765/api/v1",
      apiToken,
      masterKey,
      databaseUrl,
      ...(app.isPackaged
        ? {
            backendExecutable: join(
              process.resourcesPath,
              "backend",
              "job-apply-pro-backend.exe",
            ),
            browserEngine: "msedge" as const,
            browserRuntimePath: join(
              process.resourcesPath,
              "playwright-browsers",
            ),
          }
        : { browserEngine: "chromium" as const }),
      ...(process.env.JAP_PYTHON_PATH
        ? { pythonPath: process.env.JAP_PYTHON_PATH }
        : {}),
    });
    const hasUpdateFeed =
      app.isPackaged &&
      existsSync(join(process.resourcesPath, "app-update.yml"));
    updateManager = new UpdateManager(
      hasUpdateFeed,
      app.getVersion(),
      async () => {
        await backendSupervisor?.prepareUpdate();
        notificationManager?.stop();
        quitRequested = true;
      },
      app.isPackaged
        ? "Automatic updates are unavailable for this private build. Install a separately verified newer build manually."
        : undefined,
    );
    notificationManager = new DesktopNotificationManager(
      async () => {
        if (!backendSupervisor || !updateManager) {
          throw new Error("Desktop services are not initialized.");
        }
        const [
          workflows,
          challenges,
          communications,
          followUps,
          calendarEvents,
          backups,
        ] = await Promise.all([
          backendSupervisor.client.listWorkflows(),
          backendSupervisor.client.listChallengeSessions(),
          backendSupervisor.client.listCommunicationRecords(),
          backendSupervisor.client.listFollowUps(),
          backendSupervisor.client.listSyncedCalendarEvents(),
          backendSupervisor.client.listBackups(),
        ]);
        return {
          workflows,
          challenges,
          communications,
          followUps,
          calendarEvents,
          backups,
          updateStatus: updateManager.status,
        };
      },
      new FileNotificationStateStore(
        join(userDataPath, "notification-state.json"),
      ),
      {
        isSupported: () => Notification.isSupported(),
        show: (item, onActivate) => {
          const notification = new Notification({
            title: item.title,
            body: item.body,
            silent: true,
            timeoutType: "default",
          });
          notification.once("click", onActivate);
          notification.show();
        },
      },
      (item) => {
        const window = BrowserWindow.getAllWindows()[0] ?? createMainWindow();
        if (window.isMinimized()) window.restore();
        window.show();
        window.focus();
        const deliver = () =>
          window.webContents.send("notifications:activated", item.destination);
        if (window.webContents.isLoading()) {
          window.webContents.once("did-finish-load", deliver);
        } else {
          deliver();
        }
      },
    );
    await notificationManager.initialize();
    if (quitRequested) {
      notificationManager.stop();
      return;
    }
    registerWorkbenchIpc(backendSupervisor, updateManager, notificationManager);
    registerRuntimeCapabilityIpc(runtimeCapabilityStore, runtimeCapabilities);
    backendSupervisor.onStatus((status) => {
      for (const window of BrowserWindow.getAllWindows()) {
        window.webContents.send("workbench:status", status);
      }
      if (status.state === "ready") void notificationManager?.refresh();
    });
    updateManager.onStatus((status) => {
      for (const window of BrowserWindow.getAllWindows()) {
        window.webContents.send("updates:status", status);
      }
      // Update status arrives during startup, before authenticated API readiness.
      // Do not turn that expected startup interval into a workspace failure.
      if (backendSupervisor?.status.state === "ready")
        void notificationManager?.refresh();
    });
    notificationManager.onStatus((status) => {
      for (const window of BrowserWindow.getAllWindows()) {
        window.webContents.send("notifications:status", status);
      }
    });
    createMainWindow();
    // Supervisor publishes sanitized, ownership-aware failures itself.
    void backendSupervisor.start().catch(() => undefined);
    if (hasUpdateFeed) void updateManager.check();

    app.on("activate", () => {
      if (BrowserWindow.getAllWindows().length === 0) createMainWindow();
    });
  })
  .catch((error: unknown) => {
    dialog.showErrorBox(
      error instanceof RestoreAdmissionError
        ? "Job Apply Pro — restore recovery required"
        : error instanceof InstalledRecoveryError
          ? "Job Apply Pro — restore recovery could not continue"
          : error instanceof MissingMasterKeyError
            ? "Job Apply Pro — encryption key recovery required"
            : "Job Apply Pro could not start",
      error instanceof RestoreAdmissionError
        ? RESTORE_ADMISSION_MESSAGE
        : error instanceof InstalledRecoveryError
          ? INSTALLED_RECOVERY_MESSAGE
          : error instanceof MissingMasterKeyError
            ? MISSING_MASTER_KEY_MESSAGE
            : "The encrypted local workspace could not be initialized. Preserve the workspace and open diagnostics before retrying.",
    );
    app.quit();
  });

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", (event) => {
  if (quitAuthorized || !hasSingleInstanceLock) return;
  event.preventDefault();
  if (quitInProgress) return;
  quitInProgress = true;
  quitRequested = true;
  notificationManager?.stop();
  void Promise.resolve(backendSupervisor?.shutdown())
    .then(() => {
      quitAuthorized = true;
      app.quit();
    })
    .catch(() => {
      quitRequested = false;
      if (app.isReady()) {
        const window = BrowserWindow.getAllWindows()[0] ?? createMainWindow();
        if (window.isMinimized()) window.restore();
        window.show();
        window.focus();
      }
      dialog.showErrorBox(
        "Job Apply Pro must remain open",
        backendSupervisor?.status.message ??
          "Safe backend shutdown has not been confirmed. Keep the app open and review recovery status.",
      );
    })
    .finally(() => {
      quitInProgress = false;
    });
});
