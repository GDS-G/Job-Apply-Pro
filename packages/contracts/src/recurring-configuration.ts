import type { SearchPolicyReference } from "./search-policy.js";
export interface DailyWorkflowSchedule {
  id: string;
  profile_id: string;
  enabled: boolean;
  time_zone: string;
  hour: number;
  minute: number;
  weekdays: number[];
  max_catch_up_days: number;
  max_jobs_per_run: number;
  search_policies?: SearchPolicyReference[];
}
export interface ScheduleConfiguration {
  policy: DailyWorkflowSchedule;
  revision: number;
}
export interface ScheduleUpdate {
  policy: DailyWorkflowSchedule;
  expected_revision: number;
}
export interface ProfileDispatchBudget {
  profile_id: string;
  revision: number;
  max_dispatches_per_utc_day: number;
}
export interface BudgetUpdate {
  max_dispatches_per_utc_day: number;
  expected_revision: number;
}
export interface OfflineRunSummary {
  occurrence: {
    id: string;
    schedule_id: string;
    profile_id: string;
    local_date: string;
    time_zone: string;
    scheduled_at: string;
  };
  observed_at: string;
  status: "COMPLETED" | "FAILED" | "UNCERTAIN";
  jobs_discovered: number;
  discovery_truncated: boolean;
  duplicates: number;
  skipped: number;
  review_required: number;
  cap_deferred: number;
  dispatch_reserved: number;
  submission_attempted: number;
  submission_confirmed: number;
  unconfirmed_submissions: number;
  unknown_dispatches: number;
  errors: number;
  pending_captchas: number;
  pending_assessments: number;
  required_user_actions: number;
  recruiter_messages: number;
  upcoming_interviews: number;
  notices: {
    workflow_id: string | null;
    reason: string;
    next_action: string;
  }[];
}
export interface RecurringConfiguration {
  execution_available: false;
  execution_mode: "OFFLINE_ONLY";
  schedules: ScheduleConfiguration[];
  budget: ProfileDispatchBudget | null;
  summaries: OfflineRunSummary[];
}
export interface RecurringConfigurationApi {
  getRecurringConfiguration(profileId: string): Promise<RecurringConfiguration>;
  saveRecurringSchedule(
    profileId: string,
    command: ScheduleUpdate,
  ): Promise<ScheduleConfiguration>;
  saveRecurringBudget(
    profileId: string,
    command: BudgetUpdate,
  ): Promise<ProfileDispatchBudget>;
}
