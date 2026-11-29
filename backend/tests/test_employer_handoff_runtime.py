from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import AnyHttpUrl
from sqlalchemy import select
from sqlalchemy.orm import Session

from job_apply_pro.browser.client import BrowserWorkerClient
from job_apply_pro.domain.browser import BrowserAction, BrowserSessionCreate
from job_apply_pro.domain.employer_handoff import EmployerHandoffAdmission, EmployerHandoffApproval
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.services.browser_runtime import BrowserPolicyError
from job_apply_pro.storage.models import ApplicationRow, JobRow
from test_browser_runtime import _create_workflow, _service
from test_employer_handoff_repository import setup
from test_opaque_target_runtime import server


def test_central_guard_blocks_all_legacy_mutations_and_profile_recovery(
    session: Session, tmp_path: Path
) -> None:
    repo, template, _ = setup(session)
    worker = BrowserWorkerClient(timeout_seconds=75)
    service = _service(session, tmp_path, worker)
    service._employer_handoffs = repo
    source_state: dict[str, Any] = {}
    target_state: dict[str, Any] = {}
    try:
        with server(source_state) as source, server(target_state) as target:
            source_state["body"] = f'<a href="{target}/apply?job=fixture42">Apply</a>'
            workflow_id = _create_workflow(session)
            app = session.scalar(
                select(ApplicationRow).where(ApplicationRow.workflow_id == workflow_id)
            )
            assert app is not None
            job = session.get(JobRow, app.job_id)
            assert job is not None
            job.source_url = source
            session.commit()
            captured = service.create_session(
                BrowserSessionCreate(
                    workflow_id=workflow_id, start_url=AnyHttpUrl(source), profile_name="source"
                )
            )
            seen = captured.observation
            assert seen is not None
            observed_target = seen.controls[0].observed_target
            assert observed_target is not None
            admission = EmployerHandoffAdmission(
                id="real-admission",
                context=template.context.model_copy(
                    update={
                        "application_id": app.id,
                        "job_id": app.job_id,
                        "profile_id": app.profile_id,
                        "workflow_id": workflow_id,
                        "source_session_id": captured.id,
                        "source_workflow_id": workflow_id,
                    }
                ),
                target=observed_target,
                control_key=seen.controls[0].control_key,
                source_page_fingerprint=seen.page_fingerprint,
                target_profile_name="private-target",
                review_fingerprint="a" * 64,
                state="PREPARED",
                created_at=utc_now(),
                updated_at=utc_now(),
                expires_at=utc_now() + timedelta(minutes=5),
            )
            repo.add_admission(admission)
            with pytest.raises(BrowserPolicyError, match="explicit handoff"):
                service.create_session(
                    BrowserSessionCreate(
                        workflow_id=workflow_id, start_url=AnyHttpUrl(target), profile_name="bypass"
                    )
                )
            opened = service.create_employer_target(
                admission.id,
                EmployerHandoffApproval(
                    expected_review_fingerprint=admission.review_fingerprint,
                    approved_target_origin=target,
                    confirmation_phrase="OPEN REVIEWED EMPLOYER DESTINATION",
                ),
            )
            assert repo.is_private_session(opened.id)
            assert repo.admission(admission.id).state == "LAUNCHED"
            for kind in ["FILL", "CLICK", "UPLOAD", "NAVIGATE"]:
                with pytest.raises(BrowserPolicyError, match="destination binding"):
                    service.execute_action(
                        opened.id,
                        BrowserAction.model_validate(dict(kind=kind, intended_result="Fixture")),
                    )
            with pytest.raises(BrowserPolicyError, match="fresh admission"):
                service.restart(opened.id)
            service.stop(opened.id)
            with pytest.raises(BrowserPolicyError):
                service.create_session(
                    BrowserSessionCreate(
                        workflow_id=workflow_id,
                        start_url=AnyHttpUrl(target),
                        profile_name="private-target",
                    )
                )
    finally:
        worker.close()


def test_gate_cannot_be_omitted_when_external_automation_is_enabled(
    session: Session, tmp_path: Path
) -> None:
    from unittest.mock import Mock

    from job_apply_pro.services.browser_runtime import BrowserRuntimeService

    with pytest.raises(BrowserPolicyError, match="requires employer admission storage"):
        BrowserRuntimeService(
            Mock(),
            Mock(),
            Mock(),
            Mock(),
            Mock(),
            Mock(),
            browser_data_dir=tmp_path,
            browser_artifact_dir=tmp_path,
            default_headless=True,
            automation_enabled=True,
        )


def test_source_less_discovery_can_capture_but_cannot_mutate(
    session: Session, tmp_path: Path
) -> None:
    repo, _, _ = setup(session)
    worker = BrowserWorkerClient(timeout_seconds=75)
    service = _service(session, tmp_path, worker)
    service._employer_handoffs = repo
    try:
        with server({"body": "<h1>Job search</h1><button>Continue</button>"}) as source:
            created = service.create_session(
                BrowserSessionCreate(
                    workflow_id=_create_workflow(session),
                    start_url=AnyHttpUrl(source),
                    profile_name="read-only-discovery",
                )
            )
            assert created.observation is not None
            assert service.observe(created.id).observation is not None
            for kind in ["FILL", "CLICK", "UPLOAD", "NAVIGATE"]:
                with pytest.raises(BrowserPolicyError, match="explicit handoff admission"):
                    service.execute_action(
                        created.id,
                        BrowserAction.model_validate(
                            {"kind": kind, "intended_result": "Must not mutate discovery"}
                        ),
                    )
    finally:
        worker.close()
