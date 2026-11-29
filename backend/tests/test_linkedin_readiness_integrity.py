"""Provider-adapter boundaries around the existing readiness policy."""

from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from job_apply_pro.api.routes import job_readiness as readiness_routes
from job_apply_pro.domain.greenhouse_application import (
    GREENHOUSE_APPLICATION_LAUNCH_CONFIRMATION,
    GreenhouseApplicationLaunchApproval,
    GreenhouseApplicationLaunchError,
)
from job_apply_pro.domain.job_discovery import LinkedInSavedJobReview
from job_apply_pro.domain.job_readiness import JobReadinessError, QualificationRequest
from job_apply_pro.services.greenhouse_application import GreenhouseApplicationService
from job_apply_pro.storage.job_discovery_repository import LinkedInImportConflictError
from job_apply_pro.storage.models import ApplicationRow, JobDiscoverySnapshotRow, JobRow
from linkedin_saved_source_fixtures import CaptureFixture
from test_greenhouse_discovery_import import profile
from test_job_readiness import Fixture
from test_linkedin_saved_source import counts


@pytest.mark.parametrize(
    "damage", ["text", "row_fingerprint", "discriminator", "job_title", "capture"]
)
def test_saved_linkedin_source_tampering_blocks_readiness(
    session: Session, tmp_path: Path, damage: str
) -> None:
    fixture = Fixture(session, tmp_path, provider="linkedin")
    before = fixture.service.snapshot(fixture.application_id)
    assert before.source and len(before.spans) == 2
    assert [span.text for span in before.spans] == ["Python is mandatory.", "Docker is preferred."]
    row = session.get(JobDiscoverySnapshotRow, before.job_id)
    job = session.get(JobRow, before.job_id)
    assert row and job
    if damage == "text":
        row.review_json = {**row.review_json, "description": "Changed text"}
    elif damage == "row_fingerprint":
        row.review_fingerprint = "f" * 64
    elif damage == "discriminator":
        job.source = "greenhouse-public"
    elif damage == "job_title":
        job.title += " Changed"
    else:
        captured = LinkedInSavedJobReview.model_validate(row.review_json).capture
        capture_payload: dict[str, object] = captured.model_dump(mode="json")
        row.review_json = {
            **row.review_json,
            "capture": {
                **capture_payload,
                "run_id": "not-a-captured-run",
            },
        }
    session.commit()
    with pytest.raises(JobReadinessError):
        fixture.service.snapshot(fixture.application_id)


def test_foreign_profile_locked_claims_cannot_clear_linkedin_requirements(
    session: Session, tmp_path: Path
) -> None:
    target = Fixture(session, tmp_path / "one", provider="linkedin")
    other = Fixture(session, tmp_path / "two", provider="linkedin")
    target.requirements()
    approval = target.qualification()
    data = approval.model_dump(
        exclude={
            "review_fingerprint",
            "approve_eligibility",
            "confirmation_phrase",
        }
    )
    for finding in data["findings"]:
        finding["claim_ids"] = other.claim_ids
    with pytest.raises(JobReadinessError):
        target.service.preview_qualification(QualificationRequest.model_validate(data))
    assert target.service.snapshot(target.application_id).qualification_review is None


def test_import_cannot_rebind_existing_application_collision(session: Session) -> None:
    capture = CaptureFixture(session, profile(session))
    saved = capture.service.import_job(capture.run_id, capture.command())
    assert saved.application
    application = session.get(ApplicationRow, saved.application.id)
    assert application
    other = profile(session, "Other profile")
    application.profile_id = other
    session.commit()
    before = counts(session)
    with pytest.raises(LinkedInImportConflictError):
        capture.service.import_job(capture.run_id, capture.command())
    assert counts(session) == before
    persisted = session.get(ApplicationRow, application.id)
    assert persisted is not None
    assert persisted.profile_id == other


def test_ready_linkedin_source_is_refused_by_greenhouse_service_and_api(
    session: Session, tmp_path: Path
) -> None:
    fixture = Fixture(session, tmp_path, provider="linkedin")
    fixture.ready_to_select()
    ready = fixture.service.approve_resume(fixture.selection())
    assert ready.status == "READY" and ready.state == "DOCUMENTS_SELECTED"
    assert isinstance(ready.source, LinkedInSavedJobReview)
    supervised = Mock()
    service = GreenhouseApplicationService(fixture.service, supervised, fixture.knowledge)
    approval = GreenhouseApplicationLaunchApproval(
        application_id=fixture.application_id,
        review_fingerprint="0" * 64,
        profile_name="linkedin-refused-no-browser",
        confirmation_phrase=GREENHOUSE_APPLICATION_LAUNCH_CONFIRMATION,
    )
    before = counts(session)
    expected = "Complete the current reviewed Greenhouse readiness chain before launch"
    with pytest.raises(GreenhouseApplicationLaunchError, match="Greenhouse readiness chain"):
        service.preview(fixture.application_id)
    with pytest.raises(GreenhouseApplicationLaunchError, match="Greenhouse readiness chain"):
        service.start(approval)
    assert supervised.mock_calls == []

    app = FastAPI()
    app.include_router(readiness_routes.router, prefix="/api/v1")
    preview_dependency = readiness_routes.get_greenhouse_application_preview_service
    app.dependency_overrides[preview_dependency] = lambda: service
    app.dependency_overrides[readiness_routes.get_greenhouse_application_service] = lambda: service
    path = f"/api/v1/applications/{fixture.application_id}/job-review/greenhouse-launch"
    with TestClient(app) as client:
        preview = client.get(path)
        started = client.post(path, json=approval.model_dump(mode="json"))
    assert preview.status_code == started.status_code == 409
    assert preview.json() == started.json() == {"detail": expected}
    assert supervised.mock_calls == []
    assert counts(session) == before
    assert fixture.service.snapshot(fixture.application_id).status == "READY"
