"""Separate, exact native final review. Application grants never imply this consent."""

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorityContext,
    ApplicationAuthorityPreviewRequest,
    AuthorityModel,
    authority_fingerprint,
)
from job_apply_pro.domain.browser import BrowserObservation, BrowserVerification, SemanticLocator


class FinalSubmissionRequest(ApplicationAuthorityPreviewRequest):
    pass


class FinalReviewedAnswer(AuthorityModel):
    answer_id: str
    revision: int = Field(ge=1)
    question: str = Field(max_length=10000)
    value: str = Field(max_length=10000)


class FinalJobIdentity(AuthorityModel):
    employer: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    external_id: str = Field(min_length=1, max_length=200)

    @property
    def fingerprint(self) -> str:
        return authority_fingerprint(
            {k: " ".join(v.casefold().split()) for k, v in self.model_dump().items()}
        )


class FinalSubmissionPreview(AuthorityModel):
    context: ApplicationAuthorityContext
    request: FinalSubmissionRequest
    identity: FinalJobIdentity
    page_fingerprint: str = Field(min_length=1, max_length=200)
    plan_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    control_key: str = Field(min_length=1, max_length=200)
    control_label: str = Field(min_length=1, max_length=300)
    locator: SemanticLocator
    summary_text: str = Field(min_length=1, max_length=50000)
    document_name: str = Field(min_length=1, max_length=255)
    answers: tuple[FinalReviewedAnswer, ...] = Field(min_length=1, max_length=100)
    checks: tuple[BrowserVerification, ...] = Field(max_length=100)
    summary_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    notice: str = (
        "One final submission only. Missing exact confirmation consumes this approval "
        "and requires read-only reconciliation."
    )

    @model_validator(mode="after")
    def exact_review(self) -> "FinalSubmissionPreview":
        expected = authority_fingerprint(
            self.model_dump(mode="json", exclude={"review_fingerprint", "notice"})
        )
        if expected != self.review_fingerprint:
            raise ValueError("Final review fingerprint is inconsistent")
        if self.summary_fingerprint != authority_fingerprint({"text": self.summary_text}):
            raise ValueError("Final summary fingerprint is inconsistent")
        if (
            len(set(self.request.answer_ids)) != len(self.request.answer_ids)
            or len({a.answer_id for a in self.answers}) != len(self.answers)
            or self.request.destination_binding_id != self.context.destination_binding_id
            or self.request.destination_binding_revision
            != self.context.destination_binding_revision
            or self.context.document_version_id is None
        ):
            raise ValueError("Final review must retain exact unique answers and destination")
        if self.request.run_id != self.context.run_id or set(self.request.answer_ids) != {
            p.answer_id for p in self.context.answers
        }:
            raise ValueError("Final review request differs from current authority")
        if {(a.answer_id, a.revision) for a in self.answers} != {
            (a.answer_id, a.revision) for a in self.context.answers
        }:
            raise ValueError("Final answer review differs from current authority")
        return self


class FinalSubmissionApproval(FinalSubmissionRequest):
    expected_review_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation_phrase: Literal["SUBMIT THIS EXACT APPLICATION"]


class FinalSubmissionEvent(AuthorityModel):
    status: Literal["DISPATCHING", "UNCERTAIN", "CONFIRMED"]
    occurred_at: datetime
    browser_action_id: str | None = None
    evidence_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    evidence_observation: BrowserObservation | None = None
    reason: Literal["APPROVED", "UNPROVEN", "OBSERVED_RECEIPT", "RECONCILED_RECEIPT"]


class FinalSubmissionReceipt(AuthorityModel):
    id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    preview: FinalSubmissionPreview
    approval: FinalSubmissionApproval
    events: tuple[FinalSubmissionEvent, ...] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def history(self) -> "FinalSubmissionReceipt":
        if (
            FinalSubmissionRequest.model_validate(
                self.approval.model_dump(
                    exclude={"expected_review_fingerprint", "confirmation_phrase"}
                )
            )
            != self.preview.request
        ):
            raise ValueError("Final approval request differs from reviewed payload")
        if self.approval.expected_review_fingerprint != self.preview.review_fingerprint:
            raise ValueError("Final approval differs from reviewed payload")
        if self.events[0].status != "DISPATCHING" or self.events[0].reason != "APPROVED":
            raise ValueError("Final receipt must begin with immutable admission")
        for before, after in zip(self.events, self.events[1:], strict=False):
            if (
                before.status == "CONFIRMED"
                or after.status == "DISPATCHING"
                or before.status == after.status
                or after.occurred_at < before.occurred_at
            ):
                raise ValueError("Final submission history is not monotonic")
        for event in self.events:
            if event.occurred_at.tzinfo is None:
                raise ValueError("Final receipt times must be aware")
            expected_reasons = {
                "DISPATCHING": {"APPROVED"},
                "UNCERTAIN": {"UNPROVEN"},
                "CONFIRMED": {"OBSERVED_RECEIPT", "RECONCILED_RECEIPT"},
            }
            if event.reason not in expected_reasons[event.status]:
                raise ValueError("Final event reason is inconsistent")
            if event.status != "CONFIRMED" and (
                event.evidence_fingerprint is not None or event.evidence_observation is not None
            ):
                raise ValueError("Unconfirmed event cannot claim verified evidence")
            if event.status == "CONFIRMED" and not (
                event.browser_action_id
                and event.evidence_fingerprint
                and event.evidence_observation
            ):
                raise ValueError("Confirmation requires exact admitted browser evidence")
        return self

    @property
    def status(self) -> Literal["DISPATCHING", "UNCERTAIN", "CONFIRMED"]:
        return self.events[-1].status


class FinalSubmissionResult(AuthorityModel):
    receipt_id: str
    application_id: str
    status: Literal["DISPATCHING", "UNCERTAIN", "CONFIRMED"]
    browser_action_id: str | None
    notice: str
