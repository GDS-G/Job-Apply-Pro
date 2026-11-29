from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from job_apply_pro.api.routes.recurring_preparation import get_preparation_repository, router
from job_apply_pro.domain.recurring_preparation import RecurringPreparationCommand
from job_apply_pro.domain.recurring_search import RecurringSearchControl
from job_apply_pro.storage.models import ApplicationRow, CandidateProfileRow, JobRow
from job_apply_pro.storage.recurring_preparation_models import RecurringPreparationRow
from job_apply_pro.storage.recurring_preparation_repository import RecurringPreparationRepository
from test_recurring_search import Clock, approve, due
from test_recurring_search import configured as configured
from test_search_policy import PROFILE
from test_search_policy import repository as repository


@pytest.fixture
def prepared(configured: Any, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, ...]:
    service, browser, preview = configured
    approve(service, preview)
    due()
    occurrence = service.tick()[0]
    repo = RecurringPreparationRepository(
        service.repository._session_factory,
        service.repository.cipher,
        service.repository.runtime_epoch,
    )
    monkeypatch.setattr("job_apply_pro.storage.recurring_preparation_repository.datetime", Clock)
    command = RecurringPreparationCommand(
        occurrence_id=occurrence.id,
        canonical_identity=occurrence.listings[0].canonical_identity,
        expected_page_fingerprint=occurrence.page_fingerprint,
    )
    return service, browser, repo, command, occurrence


def test_explicit_prepare_is_encrypted_idempotent_and_network_inert(prepared: Any) -> None:
    _, browser, repo, command, occurrence = prepared
    before = browser.opens, browser.observes
    assert repo.list_preparations(PROFILE) == []
    first = repo.prepare(PROFILE, command)
    assert first.preparation.state == "NEEDS_FULL_POSTING"
    assert first.preparation.listing == occurrence.listings[0]
    assert first.reviewed_workflow_id is None
    assert repo.prepare(PROFILE, command) == first
    assert repo.list_preparations(PROFILE) == [first]
    assert (browser.opens, browser.observes) == before
    with repo._session_factory() as session:
        assert session.scalar(select(func.count()).select_from(ApplicationRow)) == 0
        assert session.scalar(select(func.count()).select_from(JobRow)) == 0
        row = session.scalar(select(RecurringPreparationRow))
        assert (
            row
            and "Engineer" not in row.encrypted_payload
            and "linkedin" not in row.encrypted_payload
        )


def test_concurrent_prepare_creates_one_receipt(prepared: Any) -> None:
    _, _, repo, command, _ = prepared
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: repo.prepare(PROFILE, command), range(2)))
    assert results[0].preparation.id == results[1].preparation.id
    assert len(repo.list_preparations(PROFILE)) == 1


def test_later_duplicate_preserves_original_provenance(prepared: Any) -> None:
    service, _, repo, command, _ = prepared
    first = repo.prepare(PROFILE, command)
    Clock.current += timedelta(days=1)
    other = service.tick()[0]
    assert other.listings[0].disposition == "DUPLICATE"
    repeated = repo.prepare(PROFILE, command.model_copy(update={"occurrence_id": other.id}))
    assert repeated == first


@pytest.mark.parametrize("action", ["PAUSE", "REVOKE"])
def test_historical_prepare_after_pause_or_revoke_does_not_resume(
    prepared: Any, action: str
) -> None:
    service, browser, repo, command, occurrence = prepared
    grant = service.repository.get_grant(PROFILE, occurrence.grant_id)
    service.control(
        PROFILE,
        grant.id,
        RecurringSearchControl.model_validate(
            {"expected_revision": grant.revision, "action": action}
        ),
    )
    before = browser.opens
    assert repo.prepare(PROFILE, command).preparation.applications_created == 0
    assert service.tick() == [] and browser.opens == before


@pytest.mark.parametrize(
    "change", ["candidate", "identity", "page", "inactive", "source", "row_identity"]
)
def test_wrong_scope_or_tamper_fails_closed(prepared: Any, change: str) -> None:
    _, _, repo, command, _ = prepared
    if change == "candidate":
        with pytest.raises((LookupError, RuntimeError)):
            repo.prepare(uuid4(), command)
        return
    if change in {"identity", "page"}:
        key = "canonical_identity" if change == "identity" else "expected_page_fingerprint"
        with pytest.raises(RuntimeError):
            repo.prepare(PROFILE, command.model_copy(update={key: "f" * 64}))
        return
    if change == "inactive":
        with repo._transaction() as session:
            session.get(CandidateProfileRow, str(PROFILE)).status = "DRAFT"
        with pytest.raises(RuntimeError):
            repo.prepare(PROFILE, command)
        return
    result = repo.prepare(PROFILE, command)
    with repo._transaction() as session:
        row = session.get(RecurringPreparationRow, str(result.preparation.id))
        if change == "row_identity":
            row.canonical_identity = "f" * 64
        else:
            payload = result.preparation.model_dump(mode="json")
            payload["source_fingerprint"] = "f" * 64
            row.encrypted_payload = repo.cipher.encrypt_json(
                payload, context=f"recurring-preparation:{row.id}:v1"
            )
    with pytest.raises((ValueError, RuntimeError)):
        repo.list_preparations(PROFILE)


def test_api_direct_body_and_sanitized_errors(prepared: Any) -> None:
    _, _, repo, command, _ = prepared
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_preparation_repository] = lambda: repo
    client = TestClient(app)
    url = f"/search/profiles/{PROFILE}/recurring-preparations"
    assert client.get(url).json() == []
    response = client.post(url, json=command.model_dump())
    assert response.status_code == 200
    assert response.json()["preparation"]["applications_created"] == 0
    assert len(client.get(url).json()) == 1
    assert client.post(url, json={"command": command.model_dump()}).status_code == 422
    assert client.post(url, json={**command.model_dump(), "grant": "forge"}).status_code == 422
    response = client.post(
        url, json={**command.model_dump(), "expected_page_fingerprint": "sensitive-canary"}
    )
    assert response.status_code == 409 and "sensitive-canary" not in response.text


@pytest.mark.parametrize("change", ["none", "corrupt", "candidate", "multiple"])
def test_only_exact_unambiguous_full_posting_workspace_is_linked(
    prepared: Any, change: str
) -> None:
    from job_apply_pro.storage.models import JobDiscoverySnapshotRow
    from linkedin_saved_source_fixtures import CaptureFixture

    _, _, repo, command, occurrence = prepared
    value = repo.prepare(PROFILE, command)
    external_id = occurrence.listings[0].evidence.canonical_url.rstrip("/").rsplit("/", 1)[1]
    with repo._session_factory() as session:
        capture = CaptureFixture(session, str(PROFILE), external_id=external_id)
        result = capture.service.import_job(capture.run_id, capture.command())
        assert result.workflow is not None
        workflow = result.workflow.workflow_id
        application = session.scalar(
            select(ApplicationRow).where(ApplicationRow.workflow_id == workflow)
        )
        assert application is not None
        if change == "corrupt":
            source = session.get(JobDiscoverySnapshotRow, application.job_id)
            assert source is not None
            source.review_fingerprint = "f" * 64
        elif change == "candidate":
            candidate = session.get(CandidateProfileRow, str(PROFILE))
            assert candidate is not None
            other = str(uuid4())
            session.add(
                CandidateProfileRow(
                    id=other,
                    display_name="Other",
                    encrypted_contact=candidate.encrypted_contact,
                    status="ACTIVE",
                    created_at=candidate.created_at,
                    updated_at=candidate.updated_at,
                )
            )
            application.profile_id = other
        elif change == "multiple":
            session.add(
                ApplicationRow(
                    id=str(uuid4()),
                    workflow_id="another-local-workflow",
                    profile_id=application.profile_id,
                    job_id=application.job_id,
                    state=application.state,
                    created_at=application.created_at,
                    updated_at=application.updated_at,
                )
            )
        session.commit()
    resolved = repo.list_preparations(PROFILE)
    assert resolved[0].preparation == value.preparation
    assert resolved[0].reviewed_workflow_id == (workflow if change == "none" else None)
