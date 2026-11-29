"""Persistence and capture-boundary behavior, with synthetic local data only."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from job_apply_pro.domain.job_discovery import (
    LINKEDIN_SOURCE,
    LinkedInImportRequest,
    LinkedInSavedJobReview,
)
from job_apply_pro.domain.workflow import WorkflowState
from job_apply_pro.services.supervised_portals import SupervisedPortalPolicyError
from job_apply_pro.storage.database import Base
from job_apply_pro.storage.job_discovery_repository import LinkedInImportConflictError
from job_apply_pro.storage.models import (
    ApplicationRow,
    BrowserSessionRow,
    JobDiscoverySnapshotRow,
    JobRow,
    SupervisedPortalRunRow,
    WorkflowEventRow,
)
from linkedin_saved_source_fixtures import CaptureFixture
from test_greenhouse_discovery_import import profile


def counts(session: Session) -> list[int | None]:
    return [
        session.scalar(select(func.count()).select_from(model))
        for model in (JobRow, JobDiscoverySnapshotRow, ApplicationRow, WorkflowEventRow)
    ]


def test_exact_import_has_stable_identity_and_retains_original_capture(
    session: Session,
) -> None:
    capture = CaptureFixture(session, profile(session))
    command = capture.command()
    first = capture.service.import_job(capture.run_id, command)
    assert first.outcome == "IMPORTED" and first.job and first.workflow and first.application
    assert first.job.source == LINKEDIN_SOURCE and first.job.external_id == "987654321"
    assert first.application.job_id == first.job.id
    assert first.application.id == first.workflow.application_id
    assert first.application.workflow_id == first.workflow.workflow_id
    assert first.application.profile_id == first.workflow.profile_id == capture.profile_id
    assert first.workflow.state is WorkflowState.DEDUPLICATED
    assert first.workflow.allowed_controls == []
    snapshot = session.get(JobDiscoverySnapshotRow, first.job.id)
    assert snapshot
    original = dict(snapshot.review_json)
    original_source = LinkedInSavedJobReview.model_validate(original)
    before = counts(session)
    second_preview = capture.service.preview_source(capture.run_id)
    assert second_preview.capture.review_fingerprint != original_source.capture.review_fingerprint
    assert second_preview.content_fingerprint == command.content_fingerprint
    repeated = capture.service.import_job(capture.run_id, capture.command())
    assert repeated.outcome == "EXISTING" and repeated.workflow == first.workflow
    assert counts(session) == before and snapshot.review_json == original


def test_same_source_is_shared_but_workflow_is_profile_scoped(session: Session) -> None:
    first = CaptureFixture(session, profile(session))
    second = CaptureFixture(session, profile(session, "Second profile"))
    one = first.service.import_job(first.run_id, first.command())
    two = second.service.import_job(second.run_id, second.command())
    assert one.job and two.job and one.workflow and two.workflow
    assert one.job.id == two.job.id
    assert one.workflow.workflow_id != two.workflow.workflow_id
    assert one.workflow.profile_id != two.workflow.profile_id
    assert session.scalar(select(func.count(JobDiscoverySnapshotRow.job_id))) == 1


def test_distinct_job_ids_do_not_merge_even_with_identical_text(
    session: Session,
) -> None:
    profile_id = profile(session)
    one = CaptureFixture(session, profile_id)
    two = CaptureFixture(session, profile_id, external_id="987654322")
    first = one.service.import_job(one.run_id, one.command())
    second = two.service.import_job(two.run_id, two.command())
    assert first.job and second.job and first.job.id != second.job.id


@pytest.mark.parametrize("damage", ["content", "missing_snapshot", "snapshot_json", "job_hash"])
def test_changed_or_inconsistent_saved_source_is_preserved(session: Session, damage: str) -> None:
    capture = CaptureFixture(session, profile(session))
    original = capture.service.import_job(capture.run_id, capture.command())
    assert original.job
    snapshot = session.get(JobDiscoverySnapshotRow, original.job.id)
    assert snapshot
    if damage == "content":
        capture.description += "\nA changed mandatory requirement."
    elif damage == "missing_snapshot":
        session.delete(snapshot)
    elif damage == "snapshot_json":
        snapshot.review_json = {**snapshot.review_json, "description": "Replaced bytes"}
    else:
        job = session.get(JobRow, original.job.id)
        assert job
        job.description_hash = "0" * 64
    session.commit()
    before = counts(session)
    current_snapshot = session.get(JobDiscoverySnapshotRow, original.job.id)
    saved_json = dict(current_snapshot.review_json) if current_snapshot else None
    result = capture.service.import_job(capture.run_id, capture.command())
    assert result.outcome == "SOURCE_CHANGED" and result.workflow is None
    assert counts(session) == before
    preserved = session.get(JobDiscoverySnapshotRow, original.job.id)
    assert (preserved.review_json if preserved else None) == saved_json


def test_posting_changed_after_preview_is_stale_and_zero_write(
    session: Session,
) -> None:
    capture = CaptureFixture(session, profile(session))
    command = capture.command()
    before = counts(session)
    capture.description += "\nChanged since native confirmation preview."
    assert capture.service.import_job(capture.run_id, command).outcome == "STALE_REVIEW"
    assert counts(session) == before


@pytest.mark.parametrize(
    "field", ["profile_id", "workflow_id", "browser_session_id", "page_fingerprint"]
)
def test_command_confusion_is_rejected_before_observation(session: Session, field: str) -> None:
    capture = CaptureFixture(session, profile(session))
    command = capture.command()
    replacement = {
        "profile_id": profile(session, "Other selected profile"),
        "workflow_id": "other-workflow",
        "browser_session_id": "ffffffff-ffff-ffff-ffff-ffffffffffff",
        "page_fingerprint": "b" * 32,
    }[field]
    command = LinkedInImportRequest.model_validate({**command.model_dump(), field: replacement})
    before, observed = counts(session), capture.observations
    with pytest.raises(LinkedInImportConflictError):
        capture.service.import_job(capture.run_id, command)
    assert capture.observations == observed and counts(session) == before


def test_missing_profile_is_rejected_before_observation(session: Session) -> None:
    capture = CaptureFixture(session, profile(session))
    command = capture.command().model_copy(update={"profile_id": "absent"})
    before, observed = counts(session), capture.observations
    with pytest.raises(LinkedInImportConflictError):
        capture.service.import_job(capture.run_id, command)
    assert capture.observations == observed and counts(session) == before


@pytest.mark.parametrize("state", ["STOPPED", "SUBMISSION_CONFIRMED"])
def test_terminal_capture_never_observes_or_saves(session: Session, state: str) -> None:
    capture = CaptureFixture(session, profile(session))
    command = capture.command()
    capture.run = type(capture.run).model_validate({**capture.run.model_dump(), "state": state})
    before, observed = counts(session), capture.observations
    with pytest.raises(LinkedInImportConflictError):
        capture.service.import_job(capture.run_id, command)
    assert capture.observations == observed and counts(session) == before


def test_existing_reviewer_refusal_cannot_write_partial_source(
    session: Session,
) -> None:
    capture = CaptureFixture(session, profile(session))
    command = capture.command()
    before = counts(session)
    capture.failure = SupervisedPortalPolicyError(
        "Synthetic incomplete JobPosting or wrong takeover"
    )
    with pytest.raises(SupervisedPortalPolicyError):
        capture.service.import_job(capture.run_id, command)
    assert counts(session) == before


@pytest.mark.parametrize(
    "mutation",
    ["run_session", "run_profile", "stopped", "browser_state", "observation"],
)
def test_transaction_rechecks_persisted_capture_after_review(
    session: Session, mutation: str
) -> None:
    capture = CaptureFixture(session, profile(session))
    source = capture.service.preview_source(capture.run_id)
    run = session.get(SupervisedPortalRunRow, capture.run_id)
    browser = session.get(BrowserSessionRow, capture.session_id)
    assert run and browser
    if mutation == "run_session":
        run.browser_session_id = "f" * 36
    elif mutation == "run_profile":
        app = session.scalar(
            select(ApplicationRow).where(ApplicationRow.workflow_id == capture.run.workflow_id)
        )
        assert app
        app.profile_id = profile(session, "Changed profile")
    elif mutation == "stopped":
        run.state = "STOPPED"
    elif mutation == "browser_state":
        browser.state = "RUNNING"
    else:
        browser.last_observation_json = {
            "url": capture.url,
            "page_fingerprint": "b" * 32,
        }
    session.commit()
    before = counts(session)
    with pytest.raises(LinkedInImportConflictError):
        capture.repository.import_reviewed(capture.profile_id, source)
    assert counts(session) == before


def test_commit_failure_rolls_back_job_snapshot_application_and_event(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture = CaptureFixture(session, profile(session))
    command = capture.command()
    before = counts(session)

    def fail() -> None:
        session.flush()
        raise RuntimeError("synthetic interrupted import")

    monkeypatch.setattr(session, "commit", fail)
    with pytest.raises(RuntimeError, match="interrupted"):
        capture.service.import_job(capture.run_id, command)
    assert counts(session) == before


@pytest.mark.parametrize(
    "field,value",
    [
        ("page_fingerprint", "a" * 64),
        ("page_fingerprint", "short"),
        ("content_fingerprint", "a" * 32),
        ("profile_id", 3),
        ("description", "Injected text"),
    ],
)
def test_import_request_rejects_untrusted_text_types_and_wrong_hash_bounds(
    session: Session, field: str, value: object
) -> None:
    capture = CaptureFixture(session, profile(session))
    with pytest.raises(ValidationError):
        LinkedInImportRequest.model_validate({**capture.command().model_dump(), field: value})


def test_snapshot_content_self_consistency_cannot_be_forged_with_capture_hash(
    session: Session,
) -> None:
    capture = CaptureFixture(session, profile(session))
    source = capture.service.preview_source(capture.run_id)
    data = source.model_dump()
    data["content_fingerprint"] = source.capture.review_fingerprint
    with pytest.raises(ValidationError, match="content fingerprint"):
        LinkedInSavedJobReview.model_validate(data)


@pytest.mark.parametrize("cross_profile", [False, True])
def test_concurrent_local_imports_converge(tmp_path: Path, cross_profile: bool) -> None:
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'fixture.db').as_posix()}",
        connect_args={"timeout": 15},
    )
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            one = CaptureFixture(session, profile(session))
            two = CaptureFixture(session, profile(session, "Other")) if cross_profile else one
            sources = [
                one.service.preview_source(one.run_id),
                two.service.preview_source(two.run_id),
            ]
            profiles = [one.profile_id, two.profile_id]
        barrier = Barrier(2)

        def save(index: int) -> str:
            from job_apply_pro.storage.job_discovery_repository import (
                LinkedInDiscoveryRepository,
            )

            with Session(engine) as session:
                barrier.wait(timeout=10)
                result = LinkedInDiscoveryRepository(session).import_reviewed(
                    profiles[index], sources[index]
                )
                assert result.workflow
                return result.workflow.workflow_id

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(save, [0, 1]))
        assert (results[0] != results[1]) is cross_profile
        with Session(engine) as session:
            assert (
                session.scalar(
                    select(func.count(JobRow.id)).where(JobRow.source == LINKEDIN_SOURCE)
                )
                == 1
            )
            assert session.scalar(select(func.count(JobDiscoverySnapshotRow.job_id))) == 1
            assert session.scalar(
                select(func.count(ApplicationRow.id))
                .join(JobRow)
                .where(JobRow.source == LINKEDIN_SOURCE)
            ) == (2 if cross_profile else 1)
    finally:
        engine.dispose()
