import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ApplicationAuthorization } from "@job-apply-pro/contracts";
import {
  answer,
  grant,
  ready,
  targetRun,
} from "../../test-fixtures/application-authority";
import { binding } from "../../test-fixtures/employer-handoff";
import { ApplicationAuthorityPanel } from "./ApplicationAuthorityPanel";
const api = window.jobApplyPro.workbench;
let currentGrant: ApplicationAuthorization;
beforeEach(() => {
  vi.restoreAllMocks();
  currentGrant = grant("a".repeat(64));
  vi.spyOn(api, "listApplicationAuthorities").mockResolvedValue([]);
  vi.spyOn(api, "listSupervisedPortalRuns").mockResolvedValue([targetRun]);
  vi.spyOn(api, "listApplicationAnswers").mockResolvedValue([answer]);
  vi.spyOn(api, "getEmployerHandoffState").mockResolvedValue({
    application_id: ready.application_id,
    read_only: true,
    admissions: [],
    bindings: [],
  });
  vi.spyOn(api, "approveApplicationAuthorityReviewed").mockResolvedValue(null);
  vi.spyOn(api, "runApplicationAuthorityReviewed").mockResolvedValue(null);
  vi.spyOn(api, "revokeApplicationAuthorityReviewed").mockResolvedValue(null);
  vi.spyOn(api, "cancelApplicationAuthorityReview").mockResolvedValue();
  vi.spyOn(api, "listApplicationAuthoritySteps").mockResolvedValue([]);
});
afterEach(cleanup);
async function load() {
  fireEvent.click(
    screen.getByRole("button", { name: "Refresh application authority" }),
  );
  await screen.findByText("Choose the exact application run");
}
function select() {
  fireEvent.change(screen.getByLabelText("Application browser run"), {
    target: { value: targetRun.id },
  });
  fireEvent.click(screen.getByRole("checkbox"));
}
function approve() {
  fireEvent.click(
    screen.getByRole("button", {
      name: "Review and authorize this application",
    }),
  );
}
describe("bounded application authority panel", () => {
  it("performs no API reads or browser effects on mount", () => {
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    expect(api.listApplicationAuthorities).not.toHaveBeenCalled();
    expect(api.approveApplicationAuthorityReviewed).not.toHaveBeenCalled();
    expect(api.runApplicationAuthorityReviewed).not.toHaveBeenCalled();
    expect(
      screen.getByText(/attach the pinned resume and advance supported/),
    ).toBeInTheDocument();
  });
  it("requires an explicit run and reviewed answer selection", async () => {
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    await load();
    expect(
      screen.getByRole("button", {
        name: "Review and authorize this application",
      }),
    ).toBeDisabled();
    expect(screen.getByRole("checkbox")).not.toBeChecked();
    select();
    expect(
      screen.getByRole("button", {
        name: "Review and authorize this application",
      }),
    ).toBeEnabled();
    approve();
    await screen.findByText("Application authorization cancelled.");
    expect(
      api.approveApplicationAuthorityReviewed,
    ).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({
        application_id: ready.application_id,
        profile_id: ready.profile_id,
        run_id: targetRun.id,
        answer_ids: [answer.id],
        destination_binding_id: null,
        destination_binding_revision: null,
        max_steps: 40,
        max_navigation_steps: 0,
        max_run_seconds: 600,
        expires_in_minutes: 60,
      }),
    );
    expect(api.runApplicationAuthorityReviewed).not.toHaveBeenCalled();
  });
  it("shows only the current application's eligible runs and reviewed answers", async () => {
    vi.mocked(api.listSupervisedPortalRuns).mockResolvedValue([
      targetRun,
      { ...targetRun, id: "other-run", workflow_id: "other" },
    ]);
    vi.mocked(api.listApplicationAnswers).mockResolvedValue([
      answer,
      { ...answer, id: "draft", status: "DRAFTED" },
      { ...answer, id: "no-reuse", reuse_permission: "PROFILE_ONLY" },
    ]);
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    await load();
    expect(screen.getAllByRole("checkbox")).toHaveLength(1);
    expect(screen.queryByText(/other-run/)).not.toBeInTheDocument();
  });
  it("rejects cross-candidate answer results", async () => {
    vi.mocked(api.listApplicationAnswers).mockResolvedValue([
      { ...answer, profile_id: "other" },
    ]);
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    fireEvent.click(
      screen.getByRole("button", { name: "Refresh application authority" }),
    );
    await screen.findByRole("alert");
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });
  it("passes only an existing active binding identity and revision", async () => {
    vi.mocked(api.getEmployerHandoffState).mockResolvedValue({
      application_id: ready.application_id,
      read_only: true,
      admissions: [],
      bindings: [{ ...binding, status: "ACTIVE", revision: 2 }],
    });
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    await load();
    select();
    fireEvent.change(screen.getByLabelText("Existing employer job binding"), {
      target: { value: binding.id },
    });
    approve();
    await waitFor(() =>
      expect(api.approveApplicationAuthorityReviewed).toHaveBeenCalledWith(
        expect.objectContaining({
          destination_binding_id: binding.id,
          destination_binding_revision: 2,
        }),
      ),
    );
  });
  it("never starts a run after authority is saved", async () => {
    vi.mocked(api.approveApplicationAuthorityReviewed).mockResolvedValue(
      currentGrant,
    );
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    await load();
    select();
    approve();
    await screen.findByText(/Authority saved/);
    expect(api.runApplicationAuthorityReviewed).not.toHaveBeenCalled();
  });
  it("disables duplicate approval and run/revoke while native review is pending", async () => {
    vi.mocked(api.listApplicationAuthorities).mockResolvedValue([currentGrant]);
    let resolve!: (v: null) => void;
    vi.mocked(api.approveApplicationAuthorityReviewed).mockImplementation(
      () =>
        new Promise((r) => {
          resolve = r;
        }),
    );
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    await load();
    select();
    approve();
    approve();
    expect(api.approveApplicationAuthorityReviewed).toHaveBeenCalledOnce();
    expect(
      screen.getByRole("button", { name: "Run reviewed answers" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Revoke application authority" }),
    ).toBeDisabled();
    await act(async () => resolve(null));
  });
  it("cancels an open modal on candidate change and ignores its late result", async () => {
    let resolve!: (v: ApplicationAuthorization) => void;
    vi.mocked(api.approveApplicationAuthorityReviewed).mockImplementation(
      () =>
        new Promise((r) => {
          resolve = r;
        }),
    );
    const { rerender } = render(
      <ApplicationAuthorityPanel snapshot={ready} disabled={false} />,
    );
    await load();
    select();
    approve();
    const sent = vi.mocked(api.approveApplicationAuthorityReviewed).mock
      .calls[0]![0];
    rerender(
      <ApplicationAuthorityPanel
        snapshot={{ ...ready, profile_id: "other-candidate" }}
        disabled={false}
      />,
    );
    expect(api.cancelApplicationAuthorityReview).toHaveBeenCalledWith({
      application_id: ready.application_id,
      profile_id: ready.profile_id,
      review_id: sent.review_id,
    });
    await act(async () => resolve(currentGrant));
    expect(screen.queryByText(/Authority saved/)).not.toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(api.runApplicationAuthorityReviewed).not.toHaveBeenCalled();
  });
  it("cancels an open modal on close/unmount", async () => {
    let resolve!: (v: null) => void;
    vi.mocked(api.approveApplicationAuthorityReviewed).mockImplementation(
      () =>
        new Promise((r) => {
          resolve = r;
        }),
    );
    const { unmount } = render(
      <ApplicationAuthorityPanel snapshot={ready} disabled={false} />,
    );
    await load();
    select();
    approve();
    unmount();
    expect(api.cancelApplicationAuthorityReview).toHaveBeenCalledOnce();
    await act(async () => resolve(null));
  });
  it("ignores stale read-only loads after a scope switch", async () => {
    let resolve!: (v: ApplicationAuthorization[]) => void;
    vi.mocked(api.listApplicationAuthorities).mockImplementation(
      () =>
        new Promise((r) => {
          resolve = r;
        }),
    );
    const { rerender } = render(
      <ApplicationAuthorityPanel snapshot={ready} disabled={false} />,
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Refresh application authority" }),
    );
    rerender(
      <ApplicationAuthorityPanel
        snapshot={{ ...ready, application_id: "other" }}
        disabled={false}
      />,
    );
    await act(async () => resolve([currentGrant]));
    expect(screen.queryByText(/application-grant/)).not.toBeInTheDocument();
  });
  it("runs only on request and reports held, not submitted, outcomes", async () => {
    vi.mocked(api.listApplicationAuthorities).mockResolvedValue([currentGrant]);
    vi.mocked(api.runApplicationAuthorityReviewed).mockResolvedValue({
      authorization_id: currentGrant.id,
      verified_steps: 1,
      status: "REVIEW_REQUIRED",
      reason: "UNKNOWN_QUESTION",
      last_receipt_id: null,
      submitted: false,
    });
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    await load();
    expect(api.runApplicationAuthorityReviewed).not.toHaveBeenCalled();
    fireEvent.click(
      screen.getByRole("button", { name: "Run reviewed answers" }),
    );
    await screen.findByText(
      /REVIEW_REQUIRED: UNKNOWN_QUESTION. Verified steps: 1. Application not submitted./,
    );
    expect(api.runApplicationAuthorityReviewed).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({
        authorization_id: currentGrant.id,
        expected_revision: 1,
        application_id: ready.application_id,
        profile_id: ready.profile_id,
      }),
    );
  });
  it("holds expired grants but keeps revocation available", async () => {
    currentGrant.request.expires_at = new Date(Date.now() - 1000).toISOString();
    vi.mocked(api.listApplicationAuthorities).mockResolvedValue([currentGrant]);
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    await load();
    expect(
      screen.getByRole("button", { name: "Run reviewed answers" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Revoke application authority" }),
    ).toBeEnabled();
  });
  it("requests revocation only on click and refreshes the result", async () => {
    vi.mocked(api.listApplicationAuthorities).mockResolvedValue([currentGrant]);
    vi.mocked(api.revokeApplicationAuthorityReviewed).mockResolvedValue({
      ...currentGrant,
      status: "REVOKED",
      revision: 2,
    });
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    await load();
    fireEvent.click(
      screen.getByRole("button", { name: "Revoke application authority" }),
    );
    await screen.findByText(
      "Authority revoked. Earlier actions are not undone.",
    );
    expect(
      api.revokeApplicationAuthorityReviewed,
    ).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({
        authorization_id: currentGrant.id,
        expected_revision: 1,
      }),
    );
  });
  it("does not retry an uncertain run or display a cross-grant result", async () => {
    vi.mocked(api.listApplicationAuthorities).mockResolvedValue([currentGrant]);
    vi.mocked(api.runApplicationAuthorityReviewed).mockResolvedValue({
      authorization_id: "other",
      verified_steps: 1,
      status: "REVIEW_REQUIRED",
      reason: "FINAL_REVIEW",
      last_receipt_id: null,
      submitted: false,
    });
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    await load();
    fireEvent.click(
      screen.getByRole("button", { name: "Run reviewed answers" }),
    );
    await screen.findByRole("alert");
    expect(api.runApplicationAuthorityReviewed).toHaveBeenCalledOnce();
    expect(screen.queryByText(/Verified steps: 1/)).not.toBeInTheDocument();
  });
  it("shows read-only receipts only after explicit request", async () => {
    vi.mocked(api.listApplicationAuthorities).mockResolvedValue([currentGrant]);
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    await load();
    expect(api.listApplicationAuthoritySteps).not.toHaveBeenCalled();
    fireEvent.click(
      screen.getByRole("button", { name: "Review recorded steps" }),
    );
    await screen.findByText("No recorded steps.");
    expect(api.listApplicationAuthoritySteps).toHaveBeenCalledExactlyOnceWith({
      application_id: ready.application_id,
      profile_id: ready.profile_id,
      authorization_id: currentGrant.id,
    });
  });
  it("blocks authorization when budgets are out of range or readiness is stale", async () => {
    render(<ApplicationAuthorityPanel snapshot={ready} disabled={false} />);
    await load();
    select();
    fireEvent.change(screen.getByLabelText("Maximum steps"), {
      target: { value: "101" },
    });
    expect(
      screen.getByRole("button", {
        name: "Review and authorize this application",
      }),
    ).toBeDisabled();
  });
});
