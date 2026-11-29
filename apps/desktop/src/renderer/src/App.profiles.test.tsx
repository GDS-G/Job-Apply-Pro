import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type {
  CandidateKnowledgeSnapshot,
  CandidateProfile,
  JobReadinessSnapshot,
  WorkflowRunSnapshot,
} from "@job-apply-pro/contracts";

import { App } from "./App";

const firstWorkflow: WorkflowRunSnapshot = {
  workflow_id: "workflow-first",
  application_id: "application-first",
  profile_id: "profile-first",
  candidate_display_name: "First candidate",
  employer: "Synthetic employer",
  title: "First candidate role",
  state: "DOCUMENTS_SELECTED",
  progress: 40,
  updated_at: "2026-10-21T10:00:00Z",
  events: [],
};
const summaries = [
  { id: "profile-first", display_name: "First candidate" },
  { id: "profile-second", display_name: "Second candidate without workflow" },
];
const createdProfile: CandidateProfile = {
  id: "profile-created",
  display_name: "New candidate",
  contact: {
    full_name: "Invented Candidate",
    email: "invented@example.invalid",
  },
  status: "DRAFT",
  created_at: firstWorkflow.updated_at,
  updated_at: firstWorkflow.updated_at,
};
function knowledge(
  profileId: string,
  documentName: string,
): CandidateKnowledgeSnapshot {
  return {
    profile_id: profileId,
    documents: [
      {
        id: "document-" + profileId,
        profile_id: profileId,
        kind: "RESUME",
        display_name: documentName,
        variant_label: "Synthetic resume",
        job_family_tags: [],
        is_primary: true,
        archived: false,
        created_at: firstWorkflow.updated_at,
      },
    ],
    claims: [],
    answers: [],
  };
}
const digest = "a".repeat(64);
const ready: JobReadinessSnapshot = {
  application_id: firstWorkflow.application_id,
  profile_id: firstWorkflow.profile_id,
  workflow_id: firstWorkflow.workflow_id,
  job_id: "job-first",
  state: "DOCUMENTS_SELECTED",
  supported: true,
  status: "READY",
  source_fingerprint: digest,
  source: {
    board_token: "synthetic",
    posting_id: "123",
    title: "First reviewed source",
    employer: "Synthetic employer",
    location: null,
    source_url: "https://job-boards.greenhouse.io/synthetic/jobs/123",
    navigation_supported: true,
    description: "Python is required.",
    api_url: "https://boards-api.greenhouse.io/v1/boards/synthetic/jobs/123",
    reported_url: "https://job-boards.greenhouse.io/synthetic/jobs/123",
    provider_updated_at: null,
    fetched_at: firstWorkflow.updated_at,
    normalizer_version: "greenhouse-v1",
    review_fingerprint: digest,
    qualification_status: "NOT_EVALUATED",
  },
  spans: [{ id: "span-first", text: "Python is required." }],
  evidence_claims: [
    {
      id: "claim-first",
      profile_id: firstWorkflow.profile_id,
      canonical_key: "python",
      statement: "Reviewed Python project experience",
      claim_type: "skill",
      value: {},
      context: {},
      confidence: 1,
      verification_status: "VERIFIED",
      permitted_use: "APPLICATIONS",
      sensitivity: "PERSONAL",
      locked: true,
      created_at: firstWorkflow.updated_at,
      updated_at: firstWorkflow.updated_at,
    },
  ],
  requirements_review: {
    id: "requirements-first",
    revision: 1,
    created_at: firstWorkflow.updated_at,
    application_id: firstWorkflow.application_id,
    job_id: "job-first",
    source_fingerprint: digest,
    requirements: [
      {
        id: "requirement-first",
        span_id: "span-first",
        text: "Python is required.",
        classification: "MANDATORY",
      },
    ],
    requirements_fingerprint: digest,
    review_fingerprint: digest,
    notice: "Synthetic reviewed requirement",
  },
  qualification_review: {
    id: "qualification-first",
    revision: 1,
    created_at: firstWorkflow.updated_at,
    application_id: firstWorkflow.application_id,
    requirements_review_id: "requirements-first",
    requirements_fingerprint: digest,
    candidate_fingerprint: digest,
    policy_version: "reviewed-job-readiness/1",
    findings: [
      {
        requirement_id: "requirement-first",
        text: "Python is required.",
        classification: "MANDATORY",
        status: "SUPPORTED",
        claim_ids: ["claim-first"],
      },
    ],
    mandatory_count: 1,
    mandatory_supported: 1,
    preferred_count: 0,
    preferred_supported: 0,
    coverage_score: 1,
    evaluable: true,
    eligible: true,
    review_fingerprint: digest,
    notice: "Synthetic local review",
    eligibility_approved: true,
  },
  selection_review: {
    id: "selection-first",
    revision: 1,
    created_at: firstWorkflow.updated_at,
    application_id: firstWorkflow.application_id,
    requirements_review_id: "requirements-first",
    qualification_review_id: "qualification-first",
    requirements_fingerprint: digest,
    candidate_fingerprint: digest,
    document_fingerprint: digest,
    document_version_id: "resume-version-first",
    review_fingerprint: digest,
    policy_version: "reviewed-job-readiness/1",
  },
  allowed_actions: [],
  notice: "Synthetic local READY snapshot",
};

function installCatalog(workflows = [firstWorkflow]) {
  const api = window.jobApplyPro.workbench;
  const list = vi.spyOn(api, "listCandidates").mockResolvedValue(summaries);
  vi.spyOn(api, "listWorkflows").mockResolvedValue(workflows);
  vi.spyOn(api, "getCandidateKnowledge").mockImplementation(async (profileId) =>
    knowledge(
      profileId,
      profileId === "profile-first"
        ? "First private resume"
        : "Second private resume",
    ),
  );
  return { api, list };
}

function fillProfileForm() {
  fireEvent.change(screen.getByLabelText("Profile label"), {
    target: { value: createdProfile.display_name },
  });
  fireEvent.change(screen.getByLabelText("Full name"), {
    target: { value: createdProfile.contact.full_name },
  });
  fireEvent.change(screen.getByLabelText("Email"), {
    target: { value: createdProfile.contact.email },
  });
}

describe("candidate profile management", () => {
  beforeEach(() => {
    // Explicit refreshes below exercise overlapping polling deterministically.
    vi.spyOn(window, "setInterval").mockImplementation(() => 0);
  });
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("selects a persisted profile without a workflow and clears reviewed source, resume and application scope", async () => {
    const { api, list } = installCatalog();
    vi.spyOn(api, "getJobReadiness").mockResolvedValue(ready);
    const approve = vi.spyOn(api, "approveJobResume");
    render(<App />);
    await screen.findByText("First private resume");
    const readiness = document.getElementById("job-readiness")!;
    fireEvent.click(
      within(readiness).getByRole("button", {
        name: "Load saved job evidence",
      }),
    );
    await within(readiness).findByText(/resume-version-first/);
    expect(readiness).toHaveTextContent("First reviewed source");

    fireEvent.change(screen.getByLabelText("Active candidate profile"), {
      target: { value: "profile-second" },
    });
    await screen.findByText("Second private resume");
    expect(screen.queryByText("First private resume")).not.toBeInTheDocument();
    expect(document.getElementById("job-readiness")).not.toHaveTextContent(
      "resume-version-first",
    );
    expect(document.getElementById("job-readiness")).not.toHaveTextContent(
      "First reviewed source",
    );
    for (const selector of screen.getAllByLabelText("Target application"))
      expect(selector).toHaveValue("");
    fireEvent.click(
      within(document.getElementById("workflow-queue")!).getByRole("button", {
        name: "Refresh",
      }),
    );
    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
    expect(screen.getByLabelText("Active candidate profile")).toHaveValue(
      "profile-second",
    );

    fireEvent.change(screen.getByLabelText("Active candidate profile"), {
      target: { value: "profile-first" },
    });
    await screen.findByText("First private resume");
    fireEvent.click(
      within(document.getElementById("job-readiness")!).getByRole("button", {
        name: "Load saved job evidence",
      }),
    );
    await within(document.getElementById("job-readiness")!).findByText(
      /resume-version-first/,
    );
    expect(approve).not.toHaveBeenCalled();
  });

  it("ignores a saved readiness result that arrives after selecting a profile without a workflow", async () => {
    const { api } = installCatalog();
    let finishOld!: (value: JobReadinessSnapshot) => void;
    const old = new Promise<JobReadinessSnapshot>((resolve) => {
      finishOld = resolve;
    });
    const getReadiness = vi
      .spyOn(api, "getJobReadiness")
      .mockReturnValueOnce(old);
    render(<App />);
    await screen.findByText("First private resume");
    fireEvent.click(
      within(document.getElementById("job-readiness")!).getByRole("button", {
        name: "Load saved job evidence",
      }),
    );
    await waitFor(() =>
      expect(getReadiness).toHaveBeenCalledWith(firstWorkflow.application_id),
    );
    fireEvent.change(screen.getByLabelText("Active candidate profile"), {
      target: { value: "profile-second" },
    });
    await screen.findByText("Second private resume");
    await act(async () => {
      finishOld(ready);
    });
    const readiness = document.getElementById("job-readiness")!;
    expect(readiness).not.toHaveTextContent("First reviewed source");
    expect(readiness).not.toHaveTextContent("resume-version-first");
    expect(readiness).not.toHaveTextContent(firstWorkflow.application_id);
    fireEvent.change(screen.getByLabelText("Active candidate profile"), {
      target: { value: "profile-first" },
    });
    await screen.findByText("First private resume");
    expect(readiness).not.toHaveTextContent("First reviewed source");
    expect(readiness).not.toHaveTextContent("resume-version-first");
  });

  it.each([true, false])(
    "ignores late knowledge after a profile change (previous workflow: %s)",
    async (hasWorkflow) => {
      const { api } = installCatalog(hasWorkflow ? [firstWorkflow] : []);
      let finishOld!: (value: CandidateKnowledgeSnapshot) => void;
      const old = new Promise<CandidateKnowledgeSnapshot>((resolve) => {
        finishOld = resolve;
      });
      const getKnowledge = vi
        .mocked(api.getCandidateKnowledge)
        .mockImplementation((profileId) =>
          profileId === "profile-first"
            ? old
            : Promise.resolve(knowledge(profileId, "Second private resume")),
        );
      render(<App />);
      await waitFor(() =>
        expect(getKnowledge).toHaveBeenCalledWith("profile-first"),
      );
      fireEvent.change(screen.getByLabelText("Active candidate profile"), {
        target: { value: "profile-second" },
      });
      await screen.findByText("Second private resume");
      await act(async () => {
        finishOld(knowledge("profile-first", "Late first resume"));
      });
      expect(screen.queryByText("Late first resume")).not.toBeInTheDocument();
      expect(screen.getByText("Second private resume")).toBeInTheDocument();
    },
  );

  it("does not let a pre-create catalog and queue response hide the new profile after switching away", async () => {
    const { api, list } = installCatalog();
    vi.spyOn(api, "createCandidate").mockResolvedValue(createdProfile);
    render(<App />);
    await screen.findByText("First private resume");
    let finishCatalog!: (value: typeof summaries) => void;
    let finishQueue!: (value: WorkflowRunSnapshot[]) => void;
    const staleCatalog = new Promise<typeof summaries>((resolve) => {
      finishCatalog = resolve;
    });
    const staleQueue = new Promise<WorkflowRunSnapshot[]>((resolve) => {
      finishQueue = resolve;
    });
    list
      .mockResolvedValue([
        { id: createdProfile.id, display_name: createdProfile.display_name },
        ...summaries,
      ])
      .mockImplementationOnce(() => staleCatalog);
    vi.mocked(api.listWorkflows).mockImplementationOnce(() => staleQueue);
    fireEvent.click(
      within(document.getElementById("workflow-queue")!).getByRole("button", {
        name: "Refresh",
      }),
    );
    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
    fireEvent.click(
      screen.getByRole("button", { name: "New candidate profile" }),
    );
    fillProfileForm();
    fireEvent.submit(
      screen
        .getByRole("button", { name: "Create encrypted profile" })
        .closest("form")!,
    );
    await waitFor(() =>
      expect(screen.getByLabelText("Active candidate profile")).toHaveValue(
        createdProfile.id,
      ),
    );
    await act(async () => {
      finishCatalog([summaries[0]!]);
      finishQueue([firstWorkflow]);
    });
    expect(list).toHaveBeenCalledTimes(2);
    expect(screen.getByLabelText("Active candidate profile")).toHaveValue(
      createdProfile.id,
    );
    fireEvent.change(screen.getByLabelText("Active candidate profile"), {
      target: { value: "profile-first" },
    });
    expect(
      screen.getByRole("option", { name: createdProfile.display_name }),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Active candidate profile"), {
      target: { value: createdProfile.id },
    });
    expect(screen.getByLabelText("Active candidate profile")).toHaveValue(
      createdProfile.id,
    );
    expect(document.getElementById("job-readiness")).not.toHaveTextContent(
      firstWorkflow.application_id,
    );
  });

  it("rediscovers saved candidates without workflows on a fresh renderer mount", async () => {
    const { api, list } = installCatalog([]);
    const firstMount = render(<App />);
    await screen.findByRole("option", {
      name: "Second candidate without workflow",
    });
    firstMount.unmount();
    render(<App />);
    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
    fireEvent.change(screen.getByLabelText("Active candidate profile"), {
      target: { value: "profile-second" },
    });
    await waitFor(() =>
      expect(api.getCandidateKnowledge).toHaveBeenCalledWith("profile-second"),
    );
    expect(screen.getByLabelText("Active candidate profile")).toHaveValue(
      "profile-second",
    );
  });

  it("admits a completed slow refresh while another is pending, then refuses a late older response", async () => {
    const { api } = installCatalog();
    render(<App />);
    await screen.findByText("First private resume");
    const queue = within(document.getElementById("workflow-queue")!);
    let finishSlow!: (value: WorkflowRunSnapshot[]) => void;
    let finishLater!: (value: WorkflowRunSnapshot[]) => void;
    const slow = new Promise<WorkflowRunSnapshot[]>((resolve) => {
      finishSlow = resolve;
    });
    const later = new Promise<WorkflowRunSnapshot[]>((resolve) => {
      finishLater = resolve;
    });
    vi.mocked(api.listWorkflows)
      .mockImplementationOnce(() => slow)
      .mockImplementationOnce(() => later);
    fireEvent.click(queue.getByRole("button", { name: "Refresh" }));
    fireEvent.click(queue.getByRole("button", { name: "Refresh" }));
    await act(async () => {
      finishSlow([{ ...firstWorkflow, title: "Completed slow refresh" }]);
    });
    expect(queue.getByText("Completed slow refresh")).toBeInTheDocument();
    await act(async () => {
      finishLater([{ ...firstWorkflow, title: "Newer completed refresh" }]);
    });
    expect(queue.getByText("Newer completed refresh")).toBeInTheDocument();

    let finishOld!: (value: WorkflowRunSnapshot[]) => void;
    let finishNewest!: (value: WorkflowRunSnapshot[]) => void;
    const old = new Promise<WorkflowRunSnapshot[]>((resolve) => {
      finishOld = resolve;
    });
    const newest = new Promise<WorkflowRunSnapshot[]>((resolve) => {
      finishNewest = resolve;
    });
    vi.mocked(api.listWorkflows)
      .mockImplementationOnce(() => old)
      .mockImplementationOnce(() => newest);
    fireEvent.click(queue.getByRole("button", { name: "Refresh" }));
    fireEvent.click(queue.getByRole("button", { name: "Refresh" }));
    await act(async () => {
      finishNewest([
        { ...firstWorkflow, title: "Newest authoritative refresh" },
      ]);
    });
    await act(async () => {
      finishOld([{ ...firstWorkflow, title: "Obsolete refresh" }]);
    });
    expect(queue.getByText("Newest authoritative refresh")).toBeInTheDocument();
    expect(queue.queryByText("Obsolete refresh")).not.toBeInTheDocument();
  });

  it("clears a recovered catalog error after a successful refresh", async () => {
    const { list } = installCatalog();
    list.mockRejectedValueOnce(new Error("Synthetic catalog unavailable"));
    render(<App />);
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Synthetic catalog unavailable",
      ),
    );
    fireEvent.click(
      within(document.getElementById("workflow-queue")!).getByRole("button", {
        name: "Refresh",
      }),
    );
    await screen.findByRole("option", { name: "First candidate" });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("creates a second encrypted candidate and retains its profile-only selection across refresh", async () => {
    const { api, list } = installCatalog();
    const create = vi
      .spyOn(api, "createCandidate")
      .mockResolvedValue(createdProfile);
    render(<App />);
    await screen.findByText("First private resume");
    fireEvent.click(
      screen.getByRole("button", { name: "New candidate profile" }),
    );
    fillProfileForm();
    fireEvent.submit(
      screen
        .getByRole("button", { name: "Create encrypted profile" })
        .closest("form")!,
    );
    await waitFor(() =>
      expect(create).toHaveBeenCalledExactlyOnceWith({
        display_name: createdProfile.display_name,
        contact: createdProfile.contact,
      }),
    );
    await waitFor(() =>
      expect(screen.getByLabelText("Active candidate profile")).toHaveValue(
        createdProfile.id,
      ),
    );
    expect(document.getElementById("job-readiness")).not.toHaveTextContent(
      firstWorkflow.application_id,
    );
    for (const selector of screen.getAllByLabelText("Target application"))
      expect(selector).toHaveValue("");
    fireEvent.click(
      within(document.getElementById("workflow-queue")!).getByRole("button", {
        name: "Refresh",
      }),
    );
    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
    expect(screen.getByLabelText("Active candidate profile")).toHaveValue(
      createdProfile.id,
    );
  });

  it("creates the first encrypted candidate without a workflow", async () => {
    const { api, list } = installCatalog([]);
    list.mockResolvedValue([]);
    const create = vi
      .spyOn(api, "createCandidate")
      .mockResolvedValue(createdProfile);
    render(<App />);
    await waitFor(() => expect(list).toHaveBeenCalledOnce());
    fillProfileForm();
    fireEvent.submit(
      screen
        .getByRole("button", { name: "Create encrypted profile" })
        .closest("form")!,
    );
    await waitFor(() =>
      expect(create).toHaveBeenCalledExactlyOnceWith({
        display_name: createdProfile.display_name,
        contact: createdProfile.contact,
      }),
    );
    await waitFor(() =>
      expect(screen.getByLabelText("Active candidate profile")).toHaveValue(
        createdProfile.id,
      ),
    );
    expect(
      screen.getByRole("button", { name: "New candidate profile" }),
    ).toBeInTheDocument();
    expect(document.getElementById("job-readiness")).not.toHaveTextContent(
      firstWorkflow.application_id,
    );
  });

  it("keeps the current profile and evidence when creation is cancelled or fails", async () => {
    const { api, list } = installCatalog();
    const create = vi
      .spyOn(api, "createCandidate")
      .mockRejectedValue(new Error("Synthetic storage unavailable"));
    render(<App />);
    await screen.findByText("First private resume");
    fireEvent.click(
      screen.getByRole("button", { name: "New candidate profile" }),
    );
    fillProfileForm();
    fireEvent.click(screen.getByRole("button", { name: "Cancel new profile" }));
    expect(create).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Active candidate profile")).toHaveValue(
      "profile-first",
    );
    expect(screen.getByText("First private resume")).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "New candidate profile" }),
    );
    fillProfileForm();
    fireEvent.submit(
      screen
        .getByRole("button", { name: "Create encrypted profile" })
        .closest("form")!,
    );
    await waitFor(() => expect(create).toHaveBeenCalledOnce());
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Synthetic storage unavailable",
      ),
    );
    list.mockResolvedValue(
      summaries.map((item) =>
        item.id === "profile-first"
          ? { ...item, display_name: "First candidate refreshed" }
          : item,
      ),
    );
    fireEvent.click(
      within(document.getElementById("workflow-queue")!).getByRole("button", {
        name: "Refresh",
      }),
    );
    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
    await screen.findByRole("option", { name: "First candidate refreshed" });
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Synthetic storage unavailable",
    );
    expect(screen.getByLabelText("Active candidate profile")).toHaveValue(
      "profile-first",
    );
    expect(screen.getByText("First private resume")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Cancel new profile" }),
    ).toBeInTheDocument();
  });

  it("focuses profile management from its sidebar entry", async () => {
    installCatalog();
    render(<App />);
    await screen.findByRole("option", { name: "First candidate" });
    fireEvent.click(screen.getByRole("button", { name: "Candidate profiles" }));
    expect(document.getElementById("candidate-profiles")).toHaveFocus();
  });

  it("does not carry dirty uncontrolled fields between workflow and profile forms", async () => {
    installCatalog();
    render(<App />);
    await screen.findByText("First private resume");
    fireEvent.change(screen.getByLabelText("Employer"), {
      target: { value: "Synthetic employer draft" },
    });
    fireEvent.change(screen.getByLabelText("Role title"), {
      target: { value: "Synthetic role draft" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "New candidate profile" }),
    );
    expect(screen.getByLabelText("Profile label")).toHaveValue("");
    expect(screen.getByLabelText("Full name")).toHaveValue("");
    fillProfileForm();
    fireEvent.click(screen.getByRole("button", { name: "Cancel new profile" }));
    expect(screen.getByLabelText("Employer")).toHaveValue("");
    expect(screen.getByLabelText("Role title")).toHaveValue("");
  });
});
