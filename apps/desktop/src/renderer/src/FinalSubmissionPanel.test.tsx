import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ready, targetRun } from "../../test-fixtures/application-authority";
import {
  finalPreview,
  finalReceipt,
} from "../../test-fixtures/final-submission";
import { FinalSubmissionPanel } from "./FinalSubmissionPanel";
const api = window.jobApplyPro.workbench;
beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(api, "listSupervisedPortalRuns").mockResolvedValue([targetRun]);
  vi.spyOn(api, "listFinalSubmissions").mockResolvedValue([]);
  vi.spyOn(api, "previewFinalSubmissionReviewed").mockResolvedValue(
    finalPreview(),
  );
  vi.spyOn(api, "submitFinalApplicationReviewed").mockResolvedValue(null);
  vi.spyOn(api, "cancelFinalSubmissionReview").mockResolvedValue(null);
  vi.spyOn(api, "reconcileFinalSubmission").mockResolvedValue({
    ...finalReceipt,
    status: "CONFIRMED",
  });
});
afterEach(cleanup);
async function load() {
  fireEvent.click(screen.getByRole("button", { name: "Refresh final review" }));
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Inspect exact final application" }),
    ).toBeEnabled(),
  );
}
async function inspect() {
  await load();
  fireEvent.click(
    screen.getByRole("button", { name: "Inspect exact final application" }),
  );
  await screen.findByRole("article", {
    name: "Exact final application summary",
  });
}
it("performs no automatic reads or submission on mount", () => {
  render(<FinalSubmissionPanel snapshot={ready} disabled={false} />);
  expect(api.listFinalSubmissions).not.toHaveBeenCalled();
  expect(api.previewFinalSubmissionReviewed).not.toHaveBeenCalled();
  expect(api.submitFinalApplicationReviewed).not.toHaveBeenCalled();
});
it("shows exact summary and handles native Cancel without sending", async () => {
  render(<FinalSubmissionPanel snapshot={ready} disabled={false} />);
  await inspect();
  expect(screen.getByText(/Account fingerprint/)).toBeInTheDocument();
  fireEvent.click(
    screen.getByRole("button", { name: "Review and submit exact application" }),
  );
  await screen.findByText("Final submission cancelled.");
  expect(api.submitFinalApplicationReviewed).toHaveBeenCalledTimes(1);
});
it("locks duplicate clicks and invalidates a dismissed pending review", async () => {
  let finish!: (value: null) => void;
  vi.mocked(api.submitFinalApplicationReviewed).mockReturnValue(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  render(<FinalSubmissionPanel snapshot={ready} disabled={false} />);
  await inspect();
  const button = screen.getByRole("button", {
    name: "Review and submit exact application",
  });
  fireEvent.click(button);
  fireEvent.click(button);
  expect(api.submitFinalApplicationReviewed).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("button", { name: "Dismiss final review" }));
  await waitFor(() =>
    expect(api.cancelFinalSubmissionReview).toHaveBeenCalledTimes(1),
  );
  await act(async () => finish(null));
  expect(
    screen.queryByText("Final submission cancelled."),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("article", { name: "Exact final application summary" }),
  ).not.toBeInTheDocument();
});
it("cancels open native review when application changes", async () => {
  let finish!: (value: null) => void;
  vi.mocked(api.submitFinalApplicationReviewed).mockReturnValue(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const view = render(
    <FinalSubmissionPanel snapshot={ready} disabled={false} />,
  );
  await inspect();
  fireEvent.click(
    screen.getByRole("button", { name: "Review and submit exact application" }),
  );
  view.rerender(
    <FinalSubmissionPanel
      snapshot={{ ...ready, application_id: "other" }}
      disabled={false}
    />,
  );
  await waitFor(() =>
    expect(api.cancelFinalSubmissionReview).toHaveBeenCalledTimes(1),
  );
  await act(async () => finish(null));
  expect(
    screen.queryByText("Final submission cancelled."),
  ).not.toBeInTheDocument();
});
it("cancels on unmount and ignores a late preview", async () => {
  let finish!: (value: ReturnType<typeof finalPreview>) => void;
  vi.mocked(api.previewFinalSubmissionReviewed).mockReturnValue(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const view = render(
    <FinalSubmissionPanel snapshot={ready} disabled={false} />,
  );
  await load();
  fireEvent.click(
    screen.getByRole("button", { name: "Inspect exact final application" }),
  );
  view.unmount();
  expect(api.cancelFinalSubmissionReview).toHaveBeenCalledTimes(1);
  await act(async () => finish(finalPreview()));
  expect(api.submitFinalApplicationReviewed).not.toHaveBeenCalled();
});
it("blocks another submit for uncertain receipts and reconciles read-only", async () => {
  vi.mocked(api.listFinalSubmissions).mockResolvedValue([finalReceipt]);
  render(<FinalSubmissionPanel snapshot={ready} disabled={false} />);
  fireEvent.click(screen.getByRole("button", { name: "Refresh final review" }));
  await screen.findByRole("article", { name: "Final submission receipt" });
  expect(
    screen.getByRole("button", { name: "Inspect exact final application" }),
  ).toBeDisabled();
  fireEvent.click(
    screen.getByRole("button", {
      name: "Check exact receipt without resubmitting",
    }),
  );
  await waitFor(() =>
    expect(
      screen.queryByRole("button", {
        name: "Check exact receipt without resubmitting",
      }),
    ).not.toBeInTheDocument(),
  );
  expect(api.reconcileFinalSubmission).toHaveBeenCalledExactlyOnceWith({
    application_id: ready.application_id,
    profile_id: ready.profile_id,
    receipt_id: finalReceipt.receipt_id,
  });
  expect(api.submitFinalApplicationReviewed).not.toHaveBeenCalled();
});
