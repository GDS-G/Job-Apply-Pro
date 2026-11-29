import type {
  ScheduledApplicationGrant,
  ScheduledApplicationReview,
} from "@job-apply-pro/contracts";
import { grant, ready } from "./application-authority.js";
export const scheduleId = "44444444-4444-4444-8444-444444444444";
export const reviewId = "55555555-5555-4555-8555-555555555555";
export const scheduledGrantId = "66666666-6666-4666-8666-666666666666";
export function scheduledReview(
  profileId = ready.profile_id,
): ScheduledApplicationReview {
  const authority = grant("a".repeat(64));
  authority.context.profile_id = profileId;
  return {
    review_fingerprint: "1".repeat(64),
    preview: {
      profile_id: profileId,
      application_id: ready.application_id,
      schedule: {
        policy: {
          id: scheduleId,
          profile_id: profileId,
          enabled: true,
          time_zone: "UTC",
          hour: 0,
          minute: 0,
          weekdays: [0, 1, 2, 3, 4, 5, 6],
          max_catch_up_days: 0,
          max_jobs_per_run: 5,
          search_policies: [],
        },
        revision: 1,
      },
      budget: {
        profile_id: profileId,
        revision: 1,
        max_dispatches_per_utc_day: 5,
      },
      occurrence: {
        id: "a".repeat(64),
        schedule_id: scheduleId,
        profile_id: profileId,
        time_zone: "UTC",
        local_date: new Date().toISOString().slice(0, 10),
        scheduled_at: new Date().toISOString(),
      },
      authorization: authority,
      canonical_identity: "b".repeat(64),
      steps_fingerprint: "c".repeat(64),
      runtime_epoch: "fixture-runtime",
      requires_open_app: true,
      starts_once: true,
      final_submission_supported: false,
    },
  };
}
export function scheduledGrant(
  review = scheduledReview(),
): ScheduledApplicationGrant {
  return {
    id: scheduledGrantId,
    revision: 1,
    state: "PENDING",
    preview: review.preview,
    issued_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    report: null,
    reason: null,
    admission_id: null,
    current_runtime: true,
  };
}
