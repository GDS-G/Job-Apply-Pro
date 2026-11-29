"""Durable configuration only; no execution or provider capability."""

from uuid import UUID

from job_apply_pro.domain.recurring_configuration import (
    BudgetUpdate,
    RecurringConfiguration,
    ScheduleConfiguration,
    ScheduleUpdate,
)
from job_apply_pro.domain.recurring_workflows import ProfileDispatchBudget
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowRepository


class RecurringConfigurationService:
    def __init__(self, repository: RecurringWorkflowRepository) -> None:
        self.repository = repository

    def get(self, profile_id: UUID) -> RecurringConfiguration:
        schedules = self.repository.list_schedules(profile_id)
        return RecurringConfiguration(
            schedules=[
                ScheduleConfiguration(policy=s.policy, revision=s.revision) for s in schedules
            ],
            budget=self.repository.profile_budget(profile_id),
            summaries=self.repository.list_summaries(profile_id),
        )

    def save_schedule(self, profile_id: UUID, command: ScheduleUpdate) -> ScheduleConfiguration:
        if command.policy.profile_id != profile_id:
            raise ValueError("Schedule belongs to another candidate")
        saved = self.repository.save_schedule(
            command.policy, expected_revision=command.expected_revision
        )
        return ScheduleConfiguration(policy=saved.policy, revision=saved.revision)

    def save_budget(self, profile_id: UUID, command: BudgetUpdate) -> ProfileDispatchBudget:
        return self.repository.set_profile_budget(
            profile_id,
            command.max_dispatches_per_utc_day,
            expected_revision=command.expected_revision,
        )
