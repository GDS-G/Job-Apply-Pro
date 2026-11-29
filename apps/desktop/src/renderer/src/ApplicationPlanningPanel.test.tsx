import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type {
  FullApplicationAssessment,
  SupervisedBoardAssessment,
  SupervisedPortalRunSnapshot,
} from "@job-apply-pro/contracts";
import { run, workflow } from "../../test-fixtures/linkedin-import";
import { ApplicationPlanningPanel } from "./ApplicationPlanningPanel";
const plan: FullApplicationAssessment = {
  policy_version: "full-application-plan-v1",
  portal: run.portal,
  page_type: "APPLICATION",
  page_fingerprint: run.page_fingerprint,
  origin: new URL(run.current_url).origin,
  supported: true,
  controls: [
    {
      control_key: "field",
      label: "<img src=x onerror=alert(1)>",
      required: true,
      action: "REVIEW_FIELD",
      reason: "Review exact answer",
    },
  ],
  required_control_count: 1,
  satisfied_required_count: 0,
  ready_to_advance: false,
  navigation_control_key: null,
  final_submission_control_key: null,
  missing_requirements: ["Answer required"],
  execution_authorized: false,
  greenhouse_form: null,
  review_fingerprint: "b".repeat(64),
};
const props = { run, workflow, disabled: false };
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
const click = () =>
  fireEvent.click(
    screen.getByRole("button", { name: "Preview full application plan" }),
  );
describe("application planning preview", () => {
  it("renders escaped controls, blockers and unavailable execution", async () => {
    const preview = vi
      .spyOn(window.jobApplyPro.workbench, "previewFullApplication")
      .mockResolvedValue(plan);
    const { container } = render(<ApplicationPlanningPanel {...props} />);
    click();
    expect(
      await screen.findByText(plan.controls[0]!.label),
    ).toBeInTheDocument();
    expect(screen.getByText("Answer required")).toBeInTheDocument();
    expect(
      screen.getByText(/A preview grants no execution permission/),
    ).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
    expect(preview).toHaveBeenCalledExactlyOnceWith(
      run.id,
      run.page_fingerprint,
    );
  });
  it.each(["profile", "session", "page", "run", "disabled"])(
    "discards responses after %s changes",
    async (change) => {
      let resolve!: (value: FullApplicationAssessment) => void;
      vi.spyOn(
        window.jobApplyPro.workbench,
        "previewFullApplication",
      ).mockReturnValue(
        new Promise((done) => {
          resolve = done;
        }),
      );
      const { rerender } = render(<ApplicationPlanningPanel {...props} />);
      click();
      rerender(
        <ApplicationPlanningPanel
          {...props}
          workflow={
            change === "profile"
              ? { ...workflow, profile_id: "other" }
              : workflow
          }
          run={{
            ...run,
            ...(change === "session"
              ? { browser_session_id: "other" }
              : change === "page"
                ? { page_fingerprint: "c".repeat(32) }
                : change === "run"
                  ? { id: "other" }
                  : {}),
          }}
          disabled={change === "disabled"}
        />,
      );
      await act(async () => resolve(plan));
      expect(
        screen.queryByLabelText("Full application preview"),
      ).not.toBeInTheDocument();
    },
  );
  it("rejects mismatched current page and does not expose raw backend errors", async () => {
    vi.spyOn(
      window.jobApplyPro.workbench,
      "previewFullApplication",
    ).mockResolvedValue({ ...plan, page_fingerprint: "wrong" });
    render(<ApplicationPlanningPanel {...props} />);
    click();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Preview unavailable",
    );
    expect(
      screen.queryByLabelText("Full application preview"),
    ).not.toBeInTheDocument();
  });
  it("shows the exact employer destination as text without offering navigation", async () => {
    const route = {
      policy_version: "observed-application-route-v1" as const,
      source_portal: run.portal,
      target_portal: "GREENHOUSE" as const,
      application_mode: "FULL_APPLICATION" as const,
      source_url: run.current_url,
      source_page_fingerprint: run.page_fingerprint,
      control_key: "employer",
      label: "Apply",
      target_url: "https://boards.greenhouse.io/example/jobs/123",
      target_origin: "https://boards.greenhouse.io",
      requires_origin_approval: true,
      navigation_authorized: false as const,
      missing_requirements: ["Origin approval missing"],
      route_fingerprint: "a".repeat(64),
    };
    vi.spyOn(
      window.jobApplyPro.workbench,
      "previewApplicationRoute",
    ).mockResolvedValue(route);
    const observed = {
      control_key: "employer",
      kind: "LINK",
      label: "Apply",
    } as SupervisedPortalRunSnapshot["observed_controls"][number];
    const { container } = render(
      <ApplicationPlanningPanel
        {...props}
        run={{ ...run, observed_controls: [observed] }}
      />,
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Inspect application route: Apply" }),
    );
    expect(
      await screen.findByText(
        `Exact employer destination: ${route.target_url}`,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Separate origin approval required."),
    ).toBeInTheDocument();
    expect(container.querySelector("a")).toBeNull();
  });
  it("renders board stages and exact untrusted destinations as non-actionable text", async () => {
    const board: SupervisedBoardAssessment = {
      captured_at: "2026-11-05T00:00:00Z",
      run_id: run.id,
      browser_session_id: run.browser_session_id,
      review_fingerprint: "b".repeat(64),
      read_only: true,
      assessment: {
        policy_version: "board-observation-plan/1",
        portal: run.portal,
        source_url: run.current_url,
        source_origin: new URL(run.current_url).origin,
        page_fingerprint: run.page_fingerprint,
        stage: "JOB_DETAIL",
        disposition: "HANDOFF_REQUIRED",
        job: null,
        posting: null,
        launch_routes: [
          {
            control_key: "apply",
            label: "<script>unsafe</script>",
            mode: "EMPLOYER_HANDOFF",
            target_url: "https://example.invalid/employer",
            target_origin: "https://example.invalid",
            requires_origin_review: true,
          },
        ],
        form: {
          field_control_keys: ["name"],
          upload_control_keys: [],
          intervention_control_keys: [],
          unsatisfied_required_control_keys: ["name"],
          navigation_control_key: null,
          submission_control_key: null,
          ready_for_reviewed_navigation: false,
          submission_authorized: false,
        },
        reasons: ["Review employer destination"],
        assessment_fingerprint: "c".repeat(64),
        production_validated: false,
      },
    };
    const preview = vi
      .spyOn(window.jobApplyPro.workbench, "reviewBoardAssessment")
      .mockResolvedValue(board);
    const { container } = render(<ApplicationPlanningPanel {...props} />);
    fireEvent.click(
      screen.getByRole("button", { name: "Inspect current board stage" }),
    );
    expect(
      await screen.findByLabelText("Current board assessment"),
    ).toHaveTextContent("JOB_DETAIL");
    expect(
      screen.getByText("Missing required controls: name"),
    ).toBeInTheDocument();
    expect(container.querySelector("a, script")).toBeNull();
    expect(preview).toHaveBeenCalledExactlyOnceWith(run.id);
    preview.mockResolvedValue({ ...board, browser_session_id: "foreign" });
    fireEvent.click(
      screen.getByRole("button", { name: "Inspect current board stage" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Preview unavailable",
    );
    expect(
      screen.queryByLabelText("Current board assessment"),
    ).not.toBeInTheDocument();
  });
  it("prevents repeated preview requests", async () => {
    const preview = vi
      .spyOn(window.jobApplyPro.workbench, "previewFullApplication")
      .mockReturnValue(new Promise(() => {}));
    render(<ApplicationPlanningPanel {...props} />);
    click();
    click();
    expect(preview).toHaveBeenCalledTimes(1);
  });
});
