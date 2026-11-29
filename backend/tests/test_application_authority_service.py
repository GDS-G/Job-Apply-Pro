"""Actual readiness, encrypted answers and grant storage; browser reads are synthetic."""

from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import Mock
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from job_apply_pro.api.routes.application_authority import get_authority_service, router
from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorityApproval,
    ApplicationAuthorityPreviewRequest,
)
from job_apply_pro.domain.browser import (
    BrowserAuthorityContext,
    BrowserSessionRecord,
    BrowserSessionState,
)
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.application_authority import ApplicationAuthorityService
from job_apply_pro.storage.application_authorization_repository import (
    ApplicationAuthorizationRepository,
)
from job_apply_pro.storage.models import ApplicationAnswerRow
from job_apply_pro.storage.repositories import BrowserRuntimeRepository
from job_apply_pro.storage.supervised_portal_repository import SupervisedPortalRepository
from test_application_authorization import request as grant_request
from test_field_execution import _fixture_service
from test_job_readiness import Fixture


def setup(session: Session, tmp_path: Path) -> tuple[Any, ...]:
    f = Fixture(session, tmp_path)
    f.ready_to_select()
    f.service.approve_resume(f.selection())
    ready = f.service.snapshot(f.application_id)
    assert ready.source and ready.source.source_url
    field_service, fake, _ = _fixture_service(portal=PortalKind.GREENHOUSE, fingerprint="e" * 32)
    old = field_service._answers.get_application_answer("answer-1")
    assert old
    answer = old.model_copy(
        update={
            "application_id": f.application_id,
            "profile_id": ready.profile_id,
            "job_id": ready.job_id,
            "encrypted_question": f.cipher.encrypt_bytes(
                b"Email", context="application-answer:answer-1:question"
            ),
            "encrypted_value": f.cipher.encrypt_bytes(
                b"fixture@example.com", context="application-answer:answer-1:value"
            ),
        }
    )
    f.knowledge.add_application_answer(answer)
    url = ready.source.source_url
    origin = f"https://{urlsplit(url).hostname}"
    observed = fake.observation.model_copy(
        update={
            "url": url,
            "origin": origin,
            "observed_at": utc_now(),
            "authority_context": BrowserAuthorityContext(
                browser_context_id="b" * 43,
                account_context_fingerprint="c" * 64,
                current_url_fingerprint="d" * 64,
            ),
        }
    )
    record = BrowserSessionRecord.model_validate(
        fake.resume("source-browser").model_dump()
        | {
            "id": str(uuid4()),
            "workflow_id": ready.workflow_id,
            "current_url": url,
            "allowed_origins": [origin],
            "observation": observed,
            "state": BrowserSessionState.USER_TAKEOVER,
            "user_data_dir": str(tmp_path / "profile"),
            "artifact_dir": str(tmp_path / "artifacts"),
            "headless": True,
        }
    )
    BrowserRuntimeRepository(session).add(record)
    run = field_service._supervised.get("run")
    assert run
    run = run.model_copy(
        update={
            "id": str(uuid4()),
            "workflow_id": ready.workflow_id,
            "browser_session_id": record.id,
            "current_url": url,
            "allowed_origins": [origin],
            "page_fingerprint": observed.page_fingerprint,
        }
    )
    SupervisedPortalRepository(session).save(run)
    browser, supervised, employer = Mock(), Mock(), Mock()
    browser.observe.return_value = record
    supervised.get.return_value = run
    sessions = sessionmaker(bind=session.get_bind(), expire_on_commit=False)
    repository = ApplicationAuthorizationRepository(sessions, f.cipher)
    service = ApplicationAuthorityService(
        sessions, f.cipher, repository, f.service, browser, supervised, employer
    )
    command = ApplicationAuthorityPreviewRequest(run_id=run.id, answer_ids=(answer.id,))
    return service, f, command, browser, supervised


def test_preview_and_approval_pin_actual_ready_source_answer_and_document(
    session: Session, tmp_path: Path
) -> None:
    service, f, command, browser, _ = setup(session, tmp_path)
    context = service.preview(f.application_id, command)
    assert context.document_version_id == f.version_id
    assert context.answers[0].canonical_field == "email"
    assert context.current_url_fingerprint == "d" * 64
    grant = service.approve(
        f.application_id,
        ApplicationAuthorityApproval(**command.model_dump(), authorization=grant_request(context)),
    )
    assert service.repository.require_current(grant.id, 1, utc_now()) == grant
    assert browser.execute_permitted_action.call_count == 0
    assert "fixture@example.com" not in grant.model_dump_json()


@pytest.mark.parametrize(
    "change",
    ["workflow", "session", "origins", "account", "url", "age", "document", "answer", "duplicate"],
)
def test_context_mismatch_blocks_preview_without_issuing_grant(
    session: Session, tmp_path: Path, change: str
) -> None:
    service, f, command, browser, supervised = setup(session, tmp_path)
    record = browser.observe.return_value
    observed = record.observation
    if change == "workflow":
        supervised.get.return_value = supervised.get.return_value.model_copy(
            update={"workflow_id": "other"}
        )
    elif change == "session":
        browser.observe.return_value = record.model_copy(update={"id": "other"})
    elif change == "origins":
        browser.observe.return_value = record.model_copy(
            update={"allowed_origins": [observed.origin, "https://other.example.com"]}
        )
    elif change in {"account", "url", "age"}:
        updates = (
            {"authority_context": None}
            if change == "account"
            else {"url": "https://job-boards.greenhouse.io/other/jobs/999"}
            if change == "url"
            else {"observed_at": utc_now() - timedelta(minutes=3)}
        )
        browser.observe.return_value = record.model_copy(
            update={"observation": observed.model_copy(update=updates)}
        )
    elif change == "document":
        service.readiness = Mock(
            snapshot=Mock(
                return_value=f.service.snapshot(f.application_id).model_copy(
                    update={"status": "STALE"}
                )
            )
        )
    elif change == "answer":
        row = session.get(ApplicationAnswerRow, command.answer_ids[0])
        assert row
        row.status = "DRAFT"
        session.commit()
    else:
        command = command.model_copy(update={"answer_ids": command.answer_ids * 2})
    with pytest.raises(ValueError):
        service.preview(f.application_id, command)
    assert service.repository.list_for_application(f.application_id) == []
    assert browser.execute_permitted_action.call_count == 0


def test_api_approval_list_and_revoke_use_exact_application_scope(
    session: Session, tmp_path: Path
) -> None:
    service, f, command, _, _ = setup(session, tmp_path)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_authority_service] = lambda: service
    client = TestClient(app)
    root = f"/applications/{f.application_id}/authority"
    preview = client.post(root + "/preview", json=command.model_dump(mode="json"))
    assert preview.status_code == 200
    context = service.preview(f.application_id, command)
    approval = ApplicationAuthorityApproval(
        **command.model_dump(), authorization=grant_request(context)
    )
    granted = client.post(root, json=approval.model_dump(mode="json"))
    assert granted.status_code == 200, granted.text
    grant = granted.json()
    assert client.get(root).json()[0]["id"] == grant["id"]
    assert client.get(f"/applications/other/authority/{grant['id']}/steps").status_code == 409
    revoked = client.post(root + f"/{grant['id']}/revoke", json={"expected_revision": 1})
    assert revoked.status_code == 200 and revoked.json()["status"] == "REVOKED"
    assert (
        client.post(root + f"/{grant['id']}/revoke", json={"expected_revision": 1}).status_code
        == 409
    )
