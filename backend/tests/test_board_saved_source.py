"""Source-bound local import/readiness. All observations and applicant data are synthetic."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from board_saved_source_fixtures import BoardCaptureFixture
from job_apply_pro.domain.board_discovery import (
    BOARD_SOURCE_BY_PORTAL,
    BoardImportRequest,
    BoardSavedJobReview,
)
from job_apply_pro.domain.job_discovery import LinkedInSavedJobReview
from job_apply_pro.domain.job_readiness import JobReadinessError
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.services.board_discovery import BoardDiscoveryService
from job_apply_pro.storage.board_discovery_repository import (
    BoardDiscoveryRepository,
    BoardImportConflictError,
)
from job_apply_pro.storage.models import (
    ApplicationRow,
    BrowserSessionRow,
    JobDiscoverySnapshotRow,
    JobRow,
    SupervisedPortalRunRow,
)
from linkedin_saved_source_fixtures import CaptureFixture
from test_greenhouse_discovery_import import profile
from test_job_readiness import Fixture
from test_linkedin_saved_source import counts


@pytest.mark.parametrize("portal", BOARD_SOURCE_BY_PORTAL)
def test_import_creates_actual_local_workflow_and_retains_source_capture(
    session: Session, portal: PortalKind
) -> None:
    capture = BoardCaptureFixture(session, profile(session), portal)
    first = capture.service.import_job(capture.run_id, capture.command())
    assert first.outcome == "IMPORTED" and first.job and first.application and first.workflow
    assert first.job.source == BOARD_SOURCE_BY_PORTAL[portal]
    assert first.application.profile_id == capture.profile_id
    assert first.application.id == first.workflow.application_id
    assert first.workflow.state.value == "DEDUPLICATED"
    row = session.get(JobDiscoverySnapshotRow, first.job.id)
    assert row
    original = dict(row.review_json)
    source = BoardSavedJobReview.model_validate(original)
    assert source.capture.captured_at == capture.page.observed_at
    assert source.description == capture.description
    before = counts(session)
    capture.later_capture()
    later = capture.preview()
    assert later.capture.capture_fingerprint != source.capture.capture_fingerprint
    assert later.content_fingerprint == source.content_fingerprint
    repeated = capture.service.import_job(capture.run_id, capture.command())
    assert repeated.outcome == "EXISTING" and repeated.workflow == first.workflow
    assert counts(session) == before and row.review_json == original
    capture.browser.execute_action.assert_not_called()
    capture.browser.resume.assert_not_called()


def test_generic_linkedin_endpoint_reuses_existing_source_and_workflow(session: Session) -> None:
    capture = CaptureFixture(session, profile(session))
    original = capture.service.import_job(capture.run_id, capture.command())
    generic = BoardDiscoveryService(BoardDiscoveryRepository(session), capture, capture.service)  # type: ignore[arg-type]
    source = generic.preview_source(capture.run_id)
    assert isinstance(source, LinkedInSavedJobReview)
    before = counts(session)
    result = generic.import_job(
        capture.run_id, BoardImportRequest.model_validate(capture.command().model_dump())
    )
    assert result.outcome == "EXISTING" and result.workflow == original.workflow
    assert counts(session) == before


@pytest.mark.parametrize("portal", BOARD_SOURCE_BY_PORTAL)
def test_saved_board_source_enters_existing_readiness_pipeline(
    session: Session, tmp_path: Path, portal: PortalKind
) -> None:
    fixture = Fixture(session, tmp_path)
    capture = BoardCaptureFixture(session, fixture.profile_id, portal)
    saved = capture.service.import_job(capture.run_id, capture.command())
    assert saved.application and saved.job
    fixture.application_id = saved.application.id
    snapshot = fixture.service.snapshot(fixture.application_id)
    assert isinstance(snapshot.source, BoardSavedJobReview)
    assert [item.text for item in snapshot.spans] == [
        "Python is mandatory.",
        "Docker is preferred.",
    ]
    fixture.ready_to_select()
    ready = fixture.service.approve_resume(fixture.selection())
    assert ready.status == "READY" and ready.state.value == "DOCUMENTS_SELECTED"
    assert ready.selection_review
    assert ready.selection_review.document_version_id == fixture.version_id
    # Re-reading serialized plaintext source JSON follows the same restored snapshot path.
    row = session.get(JobDiscoverySnapshotRow, saved.job.id)
    assert row
    row.review_json = json.loads(json.dumps(row.review_json))
    session.commit()
    assert fixture.service.snapshot(fixture.application_id).status == "READY"
    assert isinstance(fixture.repository.source(saved.job.id), BoardSavedJobReview)


@pytest.mark.parametrize(
    "damage", ["text", "row_fingerprint", "source_kind", "job_title", "capture", "external_id"]
)
def test_board_snapshot_damage_blocks_readiness(
    session: Session, tmp_path: Path, damage: str
) -> None:
    fixture = Fixture(session, tmp_path)
    capture = BoardCaptureFixture(session, fixture.profile_id)
    saved = capture.service.import_job(capture.run_id, capture.command())
    assert saved.job and saved.application
    row, job = session.get(JobDiscoverySnapshotRow, saved.job.id), session.get(JobRow, saved.job.id)
    assert row and job
    if damage == "row_fingerprint":
        row.review_fingerprint = "f" * 64
    elif damage == "job_title":
        job.title = "Changed job"
    elif damage == "text":
        row.review_json = {**row.review_json, "description": "Changed description"}
    elif damage == "source_kind":
        job.source = "dice-reviewed"
    elif damage == "external_id":
        job.external_id = "other"
    else:
        source = BoardSavedJobReview.model_validate(row.review_json)
        row.review_json = {
            **row.review_json,
            "capture": {
                **source.capture.model_dump(mode="json"),
                "run_id": "ffffffff-ffff-ffff-ffff-ffffffffffff",
            },
        }
    session.commit()
    with pytest.raises(JobReadinessError):
        fixture.service.snapshot(saved.application.id)


@pytest.mark.parametrize(
    "field", ["profile_id", "workflow_id", "browser_session_id", "page_fingerprint"]
)
def test_import_rejects_capture_confusion_before_observing(session: Session, field: str) -> None:
    capture = BoardCaptureFixture(session, profile(session))
    command = capture.command()
    before, reads = counts(session), capture.browser.observe.call_count
    changes = {
        "profile_id": "missing",
        "workflow_id": "wrong",
        "browser_session_id": "f" * 36,
        "page_fingerprint": "b" * 32,
    }
    with pytest.raises(BoardImportConflictError):
        capture.service.import_job(
            capture.run_id, command.model_copy(update={field: changes[field]})
        )
    assert counts(session) == before and capture.browser.observe.call_count == reads


def test_stale_preview_has_zero_import_writes(session: Session) -> None:
    capture = BoardCaptureFixture(session, profile(session))
    command = capture.command()
    capture.description += "\nChanged requirement."
    before = counts(session)
    result = capture.service.import_job(capture.run_id, command)
    assert result.outcome == "STALE_REVIEW" and counts(session) == before


@pytest.mark.parametrize(
    "damage",
    [
        "run_session",
        "run_portal",
        "run_profile",
        "stopped",
        "uncertain",
        "browser_state",
        "origin_boundary",
        "observation",
        "posting",
        "timestamp",
    ],
)
def test_transaction_revalidates_persisted_capture_before_save(
    session: Session, damage: str
) -> None:
    capture = BoardCaptureFixture(session, profile(session))
    source = capture.preview()
    run, browser = (
        session.get(SupervisedPortalRunRow, capture.run_id),
        session.get(BrowserSessionRow, capture.session_id),
    )
    assert run and browser
    assert browser.last_observation_json is not None
    if damage == "run_session":
        run.browser_session_id = "f" * 36
    elif damage == "run_portal":
        run.portal = "DICE"
    elif damage == "run_profile":
        application = session.scalar(
            select(ApplicationRow).where(ApplicationRow.workflow_id == capture.run.workflow_id)
        )
        assert application
        application.profile_id = profile(session, "Other profile")
    elif damage == "stopped":
        run.state = "STOPPED"
    elif damage == "uncertain":
        run.state = "SUBMISSION_UNCERTAIN"
    elif damage == "browser_state":
        browser.state = "ACTIVE"
    elif damage == "origin_boundary":
        browser.allowed_origins_json = [*browser.allowed_origins_json, "https://other.example"]
    elif damage == "posting":
        browser.last_observation_json = {
            **browser.last_observation_json,
            "structured_job_postings": [],
        }
    elif damage == "timestamp":
        browser.last_observation_json = {
            **browser.last_observation_json,
            "observed_at": "2025-01-01T00:00:00Z",
        }
    else:
        browser.last_observation_json = {"url": capture.url, "page_fingerprint": "b" * 32}
    session.commit()
    before = counts(session)
    with pytest.raises(BoardImportConflictError):
        capture.repository.import_reviewed(capture.profile_id, source)
    assert counts(session) == before


@pytest.mark.parametrize("damage", ["text", "snapshot", "job_hash"])
def test_changed_saved_source_is_not_replaced(session: Session, damage: str) -> None:
    capture = BoardCaptureFixture(session, profile(session))
    first = capture.service.import_job(capture.run_id, capture.command())
    assert first.job
    row = session.get(JobDiscoverySnapshotRow, first.job.id)
    job = session.get(JobRow, first.job.id)
    assert row and job
    if damage == "text":
        capture.description += "\nChanged content."
    elif damage == "snapshot":
        row.review_json = {**row.review_json, "description": "Invalid source"}
    else:
        job.description_hash = "0" * 64
    session.commit()
    stored = dict(row.review_json)
    before = counts(session)
    result = capture.service.import_job(capture.run_id, capture.command())
    assert result.outcome == "SOURCE_CHANGED" and result.workflow is None
    assert row.review_json == stored and counts(session) == before


def test_commit_failure_rolls_back_entire_import(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture = BoardCaptureFixture(session, profile(session))
    source = capture.preview()
    before = counts(session)

    def fail() -> None:
        session.flush()
        raise RuntimeError("Interrupted fixture save")

    monkeypatch.setattr(session, "commit", fail)
    with pytest.raises(RuntimeError, match="Interrupted"):
        capture.repository.import_reviewed(capture.profile_id, source)
    assert counts(session) == before


def test_import_command_forbids_renderer_posting_data() -> None:
    with pytest.raises(ValidationError):
        BoardImportRequest.model_validate(
            {
                "profile_id": "profile",
                "workflow_id": "workflow",
                "browser_session_id": "11111111-1111-4111-8111-111111111111",
                "page_fingerprint": "a" * 32,
                "content_fingerprint": "b" * 64,
                "title": "Renderer supplied",
            }
        )


@pytest.mark.parametrize("cross_profile", [False, True])
def test_concurrent_generic_imports_converge(tmp_path: Path, cross_profile: bool) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from sqlalchemy import create_engine, func

    from job_apply_pro.storage.database import Base

    engine = create_engine(
        f"sqlite:///{(tmp_path / 'boards.db').as_posix()}", connect_args={"timeout": 15}
    )
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            one = BoardCaptureFixture(session, profile(session))
            two = BoardCaptureFixture(session, profile(session, "Other")) if cross_profile else one
            sources = [one.preview(), two.preview()]
            profiles = [one.profile_id, two.profile_id]
        barrier = Barrier(2)

        def save(index: int) -> str:
            with Session(engine) as session:
                barrier.wait(timeout=10)
                result = BoardDiscoveryRepository(session).import_reviewed(
                    profiles[index], sources[index]
                )
                assert result.workflow
                return result.workflow.workflow_id

        with ThreadPoolExecutor(max_workers=2) as pool:
            workflows = list(pool.map(save, [0, 1]))
        assert (workflows[0] != workflows[1]) is cross_profile
        with Session(engine) as session:
            assert (
                session.scalar(
                    select(func.count(JobRow.id)).where(JobRow.source == "indeed-reviewed")
                )
                == 1
            )
            assert session.scalar(select(func.count(JobDiscoverySnapshotRow.job_id))) == 1
            assert session.scalar(
                select(func.count(ApplicationRow.id))
                .join(JobRow)
                .where(JobRow.source == "indeed-reviewed")
            ) == (2 if cross_profile else 1)
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "field,value",
    [
        ("portal", "DICE"),
        ("source_url", "https://www.indeed.com/viewjob?jk=aaaaaaaaaaaaaaaa"),
        ("content_fingerprint", "f" * 64),
        ("description_hash", "f" * 64),
        ("source_kind", "linkedin-reviewed"),
    ],
)
def test_source_model_rejects_identity_and_content_confusion(
    session: Session, field: str, value: str
) -> None:
    capture = BoardCaptureFixture(session, profile(session))
    source = capture.preview()
    with pytest.raises(ValidationError):
        BoardSavedJobReview.model_validate({**source.model_dump(mode="json"), field: value})


def test_naive_or_inconsistent_capture_time_is_not_backfilled(session: Session) -> None:
    capture = BoardCaptureFixture(session, profile(session))
    source = capture.preview()
    payload = source.model_dump(mode="json")
    payload["capture"]["captured_at"] = "2026-11-05T00:00:00"
    with pytest.raises(ValidationError, match="UTC offset"):
        BoardSavedJobReview.model_validate(payload)


def test_incomplete_structured_source_cannot_be_imported(session: Session) -> None:
    capture = BoardCaptureFixture(session, profile(session))
    command = capture.command()
    capture.page = capture.page.model_copy(update={"structured_job_postings_complete": False})
    capture.browser.observe.side_effect = lambda _: capture.snapshot()
    before = counts(session)
    with pytest.raises(BoardImportConflictError, match="complete source-bound"):
        capture.service.import_job(capture.run_id, command)
    assert counts(session) == before


def test_naive_live_capture_fails_with_safe_conflict(session: Session) -> None:
    capture = BoardCaptureFixture(session, profile(session))
    capture.page = capture.page.model_copy(
        update={
            "observed_at": capture.page.observed_at.replace(tzinfo=None),
        }
    )
    with pytest.raises(BoardImportConflictError, match="incomplete or inconsistent"):
        capture.preview()
