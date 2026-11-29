"""Configuration contracts. Saving a policy never starts execution."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from job_apply_pro.domain.recurring_workflows import (
    DailyWorkflowSchedule,
    OfflineRunSummary,
    ProfileDispatchBudget,
)


class ScheduleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy: DailyWorkflowSchedule
    expected_revision: int = Field(ge=0)


class BudgetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_dispatches_per_utc_day: int = Field(ge=0, le=100)
    expected_revision: int = Field(ge=0)


class ScheduleConfiguration(BaseModel):
    policy: DailyWorkflowSchedule
    revision: int


class RecurringConfiguration(BaseModel):
    execution_available: Literal[False] = False
    execution_mode: Literal["OFFLINE_ONLY"] = "OFFLINE_ONLY"
    schedules: list[ScheduleConfiguration]
    budget: ProfileDispatchBudget | None
    summaries: list[OfflineRunSummary]
