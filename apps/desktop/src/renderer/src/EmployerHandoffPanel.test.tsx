import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { EmployerHandoffState } from "@job-apply-pro/contracts";
import {
  workflow,
  ready,
  sourceRun,
  targetRun,
  admission,
  launched,
  state,
  openInput,
  binding,
} from "../../test-fixtures/employer-handoff";
import { EmployerHandoffPanel } from "./EmployerHandoffPanel";
const onPortalStarted = vi.fn();
beforeEach(() => {
  vi.restoreAllMocks();
  onPortalStarted.mockReset();
  vi.spyOn(
    window.jobApplyPro.workbench,
    "getEmployerHandoffState",
  ).mockResolvedValue(structuredClone(state));
  vi.spyOn(
    window.jobApplyPro.workbench,
    "listSupervisedPortalRuns",
  ).mockResolvedValue([sourceRun, targetRun]);
});
afterEach(cleanup);
async function load() {
  fireEvent.click(
    screen.getByRole("button", { name: "Refresh employer handoff" }),
  );
  await screen.findByText("Choose an observed application link");
}
function open() {
  fireEvent.change(screen.getByLabelText("Observed employer link"), {
    target: { value: "apply" },
  });
  fireEvent.click(
    screen.getByRole("button", {
      name: "Review and open employer destination",
    }),
  );
}
function select() {
  fireEvent.click(
    screen.getByRole("button", {
      name: `Review destination: ${admission.target.display_url}`,
    }),
  );
}
describe("employer handoff workspace", () => {
  it("loads read-only state without opening a destination", async () => {
    const action = vi.spyOn(
      window.jobApplyPro.workbench,
      "reviewAndOpenEmployer",
    );
    render(<EmployerHandoffPanel snapshot={ready} disabled={false} />);
    await load();
    expect(action).not.toHaveBeenCalled();
    expect(
      window.jobApplyPro.workbench.getEmployerHandoffState,
    ).toHaveBeenCalledWith(workflow.application_id, workflow.profile_id);
  });
  it("launch passes only candidate/application/control and selects exact returned run", async () => {
    const action = vi
      .spyOn(window.jobApplyPro.workbench, "reviewAndOpenEmployer")
      .mockResolvedValue({ admission: launched, run: targetRun });
    render(
      <EmployerHandoffPanel
        snapshot={ready}
        disabled={false}
        onPortalStarted={onPortalStarted}
      />,
    );
    await load();
    open();
    await waitFor(() =>
      expect(onPortalStarted).toHaveBeenCalledExactlyOnceWith(targetRun),
    );
    expect(action).toHaveBeenCalledExactlyOnceWith(openInput);
  });
  it("native cancellation leaves portal selection unchanged", async () => {
    vi.spyOn(
      window.jobApplyPro.workbench,
      "reviewAndOpenEmployer",
    ).mockResolvedValue(null);
    render(
      <EmployerHandoffPanel
        snapshot={ready}
        disabled={false}
        onPortalStarted={onPortalStarted}
      />,
    );
    await load();
    open();
    expect(
      await screen.findByText("Employer launch cancelled."),
    ).toBeInTheDocument();
    expect(onPortalStarted).not.toHaveBeenCalled();
  });
  it("holds duplicate launch clicks until native review returns", async () => {
    let resolve!: (value: null) => void;
    const action = vi
      .spyOn(window.jobApplyPro.workbench, "reviewAndOpenEmployer")
      .mockReturnValue(
        new Promise((r) => {
          resolve = r;
        }),
      );
    render(<EmployerHandoffPanel snapshot={ready} disabled={false} />);
    await load();
    open();
    fireEvent.click(
      screen.getByRole("button", {
        name: "Review and open employer destination",
      }),
    );
    expect(action).toHaveBeenCalledOnce();
    await act(async () => resolve(null));
  });
  it.each(["profile", "unmount"])(
    "ignores pending launch after %s changes",
    async (kind) => {
      let resolve!: (value: {
        admission: typeof launched;
        run: typeof targetRun;
      }) => void;
      vi.spyOn(
        window.jobApplyPro.workbench,
        "reviewAndOpenEmployer",
      ).mockReturnValue(
        new Promise((r) => {
          resolve = r;
        }),
      );
      const view = render(
        <EmployerHandoffPanel
          snapshot={ready}
          disabled={false}
          onPortalStarted={onPortalStarted}
        />,
      );
      await load();
      open();
      if (kind === "unmount") view.unmount();
      else
        view.rerender(
          <EmployerHandoffPanel
            snapshot={{ ...ready, profile_id: "other" }}
            disabled={false}
            onPortalStarted={onPortalStarted}
          />,
        );
      await act(async () => resolve({ admission: launched, run: targetRun }));
      expect(onPortalStarted).not.toHaveBeenCalled();
    },
  );
  it("rejects state for a foreign profile", async () => {
    vi.mocked(
      window.jobApplyPro.workbench.getEmployerHandoffState,
    ).mockResolvedValue({
      ...state,
      admissions: [
        { ...launched, context: { ...launched.context, profile_id: "other" } },
      ],
    });
    render(<EmployerHandoffPanel snapshot={ready} disabled={false} />);
    fireEvent.click(
      screen.getByRole("button", { name: "Refresh employer handoff" }),
    );
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", {
        name: "Review and open employer destination",
      }),
    ).not.toBeInTheDocument();
  });
  it("requires explicit job identifier and native identity binding", async () => {
    const action = vi
      .spyOn(window.jobApplyPro.workbench, "reviewAndBindEmployer")
      .mockResolvedValue(null);
    render(<EmployerHandoffPanel snapshot={ready} disabled={false} />);
    await load();
    select();
    expect(
      screen.getByRole("button", { name: "Review and bind employer job" }),
    ).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Destination job identifier"), {
      target: { value: "fixture42" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Review and bind employer job" }),
    );
    await screen.findByText("Job binding cancelled.");
    expect(action).toHaveBeenCalledExactlyOnceWith({
      application_id: workflow.application_id,
      profile_id: workflow.profile_id,
      admission_id: admission.id,
      run_id: targetRun.id,
      expected_page_fingerprint: targetRun.page_fingerprint,
      evidence_kind: "EXPLICIT_REVIEW",
      employer: ready.source!.employer,
      title: ready.source!.title,
      job_identifier: "fixture42",
    });
  });
  it("keeps revocation available when eligibility becomes stale", async () => {
    vi.mocked(
      window.jobApplyPro.workbench.getEmployerHandoffState,
    ).mockResolvedValue({
      ...state,
      bindings: [{ ...binding, status: "ACTIVE" }],
    });
    const revoke = vi
      .spyOn(window.jobApplyPro.workbench, "reviewAndRevokeEmployer")
      .mockResolvedValue(null);
    render(
      <EmployerHandoffPanel
        snapshot={{ ...ready, status: "STALE" }}
        disabled={false}
      />,
    );
    await load();
    select();
    fireEvent.click(
      screen.getByRole("button", {
        name: "Review and revoke employer binding",
      }),
    );
    await screen.findByText("Revocation cancelled.");
    expect(revoke).toHaveBeenCalledExactlyOnceWith({
      application_id: workflow.application_id,
      profile_id: workflow.profile_id,
      binding_id: binding.id,
      expected_revision: binding.revision,
    });
  });
  it("ignores a stale read-only state load after switching candidates and back", async () => {
    let resolve!: (value: EmployerHandoffState) => void;
    vi.mocked(
      window.jobApplyPro.workbench.getEmployerHandoffState,
    ).mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    const view = render(
      <EmployerHandoffPanel snapshot={ready} disabled={false} />,
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Refresh employer handoff" }),
    );
    view.rerender(
      <EmployerHandoffPanel
        snapshot={{ ...ready, profile_id: "other" }}
        disabled={false}
      />,
    );
    view.rerender(<EmployerHandoffPanel snapshot={ready} disabled={false} />);
    await act(async () => resolve(state));
    expect(
      screen.queryByText("Choose an observed application link"),
    ).not.toBeInTheDocument();
  });
});
