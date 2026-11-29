import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";
afterEach(cleanup);
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import type {
  BoardApplicationResult,
  JobReadinessSnapshot,
} from "@job-apply-pro/contracts";
import { SavedBoardLaunchPanel } from "./SavedBoardLaunchPanel";
const snapshot = {
  application_id: "app",
  profile_id: "candidate",
  workflow_id: "owned",
  supported: true,
  status: "READY",
} as JobReadinessSnapshot;
const result = {
  application_id: "app",
  profile_id: "candidate",
  phase: "OPEN",
  run: { id: "new", workflow_id: "owned" },
} as BoardApplicationResult;
const review = vi.fn(),
  cancel = vi.fn();
beforeEach(() => {
  vi.resetAllMocks();
  review.mockResolvedValue(null);
  cancel.mockResolvedValue(undefined);
  window.jobApplyPro.workbench.reviewSavedBoardLaunch = review;
  window.jobApplyPro.workbench.cancelSavedBoardLaunchReview = cancel;
});
it("requires complete readiness before reviewing", () => {
  render(
    <SavedBoardLaunchPanel
      snapshot={
        { ...snapshot, status: "REQUIREMENTS_REVIEW" } as JobReadinessSnapshot
      }
      disabled={false}
    />,
  );
  expect(
    screen.getByRole("button", { name: "Review saved-board launch" }),
  ).toBeDisabled();
});
it("passes only selected identity and an unpredictable review id", async () => {
  review.mockResolvedValue(result);
  const onPortalStarted = vi.fn();
  render(
    <SavedBoardLaunchPanel
      snapshot={snapshot}
      disabled={false}
      onPortalStarted={onPortalStarted}
    />,
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Review saved-board launch" }),
  );
  await waitFor(() => expect(onPortalStarted).toHaveBeenCalledWith(result.run));
  expect(review).toHaveBeenCalledWith({
    application_id: "app",
    profile_id: "candidate",
    review_id: expect.stringMatching(/^[a-f0-9-]{36}$/),
  });
  expect(screen.getByRole("status")).toHaveTextContent("Review again");
});
it("blocks duplicate clicks and cancels review on explicit Cancel", async () => {
  let done!: (value: null) => void;
  review.mockReturnValue(
    new Promise((resolve) => {
      done = resolve;
    }),
  );
  render(<SavedBoardLaunchPanel snapshot={snapshot} disabled={false} />);
  const button = screen.getByRole("button", {
    name: "Review saved-board launch",
  });
  fireEvent.click(button);
  fireEvent.click(button);
  expect(review).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("button", { name: "Cancel launch review" }));
  expect(cancel).toHaveBeenCalledWith(review.mock.calls[0]![0]);
  await act(async () => done(null));
});
it("cancels on application switch and ignores its late result", async () => {
  let done!: (value: BoardApplicationResult) => void;
  review.mockReturnValue(
    new Promise((resolve) => {
      done = resolve;
    }),
  );
  const callback = vi.fn();
  const view = render(
    <SavedBoardLaunchPanel
      snapshot={snapshot}
      disabled={false}
      onPortalStarted={callback}
    />,
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Review saved-board launch" }),
  );
  view.rerender(
    <SavedBoardLaunchPanel
      snapshot={{ ...snapshot, application_id: "other" }}
      disabled={false}
      onPortalStarted={callback}
    />,
  );
  expect(cancel).toHaveBeenCalledWith(review.mock.calls[0]![0]);
  await act(async () => done(result));
  expect(callback).not.toHaveBeenCalled();
});
it("does not retry an uncertain backend outcome", async () => {
  review.mockRejectedValue(new Error("lost"));
  render(<SavedBoardLaunchPanel snapshot={snapshot} disabled={false} />);
  fireEvent.click(
    screen.getByRole("button", { name: "Review saved-board launch" }),
  );
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent(
      "inspect browser runs",
    ),
  );
  expect(review).toHaveBeenCalledTimes(1);
});
