"""One reviewed grant progresses bounded synthetic pages, never final submission."""

from collections.abc import Callable

import pytest

from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorization,
    ApplicationStepReceipt,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.application_coordinator import (
    ApplicationCapture,
    ApplicationCoordinator,
    ApplicationEffectEvidence,
)
from test_application_authorization import FixtureData, plan, request
from test_application_authorization import fixture as fixture


class Driver:
    def __init__(self, data: FixtureData) -> None:
        self.repo, self.context, _ = data
        self.effects = 0
        self.captures = 0
        self.before_capture: Callable[[int], None] | None = None
        self.fail = False
        self.evidence_changes: dict[str, object] = {}

    def capture(self, grant: ApplicationAuthorization) -> ApplicationCapture:
        self.captures += 1
        if self.before_capture:
            self.before_capture(self.captures)
        if self.effects == 3:
            return ApplicationCapture(context=self.context, hold="FINAL_REVIEW")
        return ApplicationCapture(
            context=self.context,
            plan=plan(
                self.context, f"field-{self.effects}", page_fingerprint=f"{self.effects + 1:032x}"
            ),
        )

    def perform(
        self, grant: ApplicationAuthorization, receipt: ApplicationStepReceipt
    ) -> ApplicationEffectEvidence:
        self.effects += 1
        if self.fail:
            raise RuntimeError("synthetic transport stopped after effect")
        return ApplicationEffectEvidence.model_validate(
            dict(
                receipt_id=receipt.id,
                application_id=grant.context.application_id,
                run_id=grant.context.run_id,
                browser_session_id=grant.context.browser_session_id,
                operation_key=receipt.plan.operation_key,
                page_fingerprint_before=receipt.plan.page_fingerprint,
                page_fingerprint_after=f"{self.effects + 1:032x}",
                execution_id=f"execution-{self.effects}",
                action_fingerprint=f"{self.effects:064x}",
                verified=True,
                **self.evidence_changes,
            )
        )


def test_one_grant_progresses_three_pages_and_stops_before_submission(fixture: FixtureData) -> None:
    repo, context, _ = fixture
    grant = repo.create(context, request(context), utc_now())
    driver = Driver(fixture)
    result = ApplicationCoordinator(repo, driver).run(grant.id, 1)
    assert result.status == "REVIEW_REQUIRED" and result.reason == "FINAL_REVIEW"
    assert result.verified_steps == driver.effects == 3
    assert result.submitted is False
    assert len(repo.list_steps(grant.id)) == 3
    assert all(item.state == "VERIFIED" for item in repo.list_steps(grant.id))


@pytest.mark.parametrize(
    "hold",
    [
        "UNKNOWN_QUESTION",
        "LOGIN",
        "CHALLENGE",
        "LEGAL_REVIEW",
        "UNSUPPORTED_CONTROL",
        "FINAL_REVIEW",
        "NOT_READY",
    ],
)
def test_required_review_never_causes_an_effect(fixture: FixtureData, hold: str) -> None:
    repo, context, _ = fixture
    grant = repo.create(context, request(context), utc_now())
    driver = Driver(fixture)

    class Held(Driver):
        def capture(self, grant: ApplicationAuthorization) -> ApplicationCapture:
            return ApplicationCapture.model_validate(dict(context=context, hold=hold))

    driver = Held(fixture)
    result = ApplicationCoordinator(repo, driver).run(grant.id, 1)
    assert result.reason == hold and driver.effects == 0
    assert not repo.list_steps(grant.id)


def test_changed_page_after_admission_never_dispatches_or_retries(fixture: FixtureData) -> None:
    repo, context, _ = fixture
    grant = repo.create(context, request(context), utc_now())
    driver = Driver(fixture)

    def change(capture: int) -> None:
        if capture == 2:
            driver.context = context.model_copy(update={"account_context_fingerprint": "0" * 64})

    driver.before_capture = change
    result = ApplicationCoordinator(repo, driver).run(grant.id, 1)
    assert result.status == "BLOCKED" and driver.effects == 0
    assert repo.list_steps(grant.id)[0].state == "ADMITTED"
    driver.context = context
    driver.before_capture = None
    assert ApplicationCoordinator(repo, driver).run(grant.id, 1).status == "BLOCKED"
    assert driver.effects == 0


def test_lost_effect_result_is_uncertain_and_never_retried(fixture: FixtureData) -> None:
    repo, context, _ = fixture
    grant = repo.create(context, request(context), utc_now())
    driver = Driver(fixture)
    driver.fail = True
    coordinator = ApplicationCoordinator(repo, driver)
    result = coordinator.run(grant.id, 1)
    assert result.status == "UNCERTAIN" and driver.effects == 1
    assert repo.list_steps(grant.id)[0].state == "UNCERTAIN"
    assert coordinator.run(grant.id, 1).status == "BLOCKED"
    assert driver.effects == 1


@pytest.mark.parametrize(
    "field",
    [
        "receipt_id",
        "application_id",
        "run_id",
        "browser_session_id",
        "operation_key",
        "page_fingerprint_before",
        "verified",
        "error",
    ],
)
def test_mismatched_or_failed_evidence_never_advances(fixture: FixtureData, field: str) -> None:
    repo, context, _ = fixture
    grant = repo.create(context, request(context), utc_now())

    class Wrong(Driver):
        def perform(
            self, grant: ApplicationAuthorization, receipt: ApplicationStepReceipt
        ) -> ApplicationEffectEvidence:
            value = super().perform(grant, receipt)
            replacement: object = (
                False
                if field == "verified"
                else "failure"
                if field == "error"
                else "0" * 64
                if field == "operation_key"
                else "0" * 32
                if field == "page_fingerprint_before"
                else "other"
            )
            return value.model_copy(update={field: replacement})

    driver = Wrong(fixture)
    result = ApplicationCoordinator(repo, driver).run(grant.id, 1)
    assert result.status == "UNCERTAIN" and result.verified_steps == 0
    assert driver.effects == 1
    assert ApplicationCoordinator(repo, driver).run(grant.id, 1).status == "BLOCKED"
    assert driver.effects == 1


def test_native_step_budget_is_hard_limit(fixture: FixtureData) -> None:
    repo, context, _ = fixture
    grant = repo.create(context, request(context, max_steps=2), utc_now())
    driver = Driver(fixture)
    result = ApplicationCoordinator(repo, driver).run(grant.id, 1)
    assert result.status == "BUDGET_REACHED"
    assert result.verified_steps == driver.effects == 2
