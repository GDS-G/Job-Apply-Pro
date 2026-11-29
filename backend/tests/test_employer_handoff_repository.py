from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from job_apply_pro.domain.browser import (
    BrowserEngine,
    BrowserObservedTarget,
    BrowserSessionRecord,
    BrowserSessionState,
)
from job_apply_pro.domain.employer_handoff import (
    EmployerDestinationBinding,
    EmployerHandoffAdmission,
    EmployerJobIdentity,
    EmployerSourceContext,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.security.keys import StaticKeyProvider
from job_apply_pro.storage.employer_handoff_repository import (
    EmployerHandoffConflictError,
    EmployerHandoffRepository,
)
from job_apply_pro.storage.models import (
    BrowserSessionRow,
    EmployerDestinationBindingRevisionRow,
    EmployerHandoffAdmissionRow,
    EmployerTargetSessionRow,
)


def setup(
    session: Session,
) -> tuple[EmployerHandoffRepository, EmployerHandoffAdmission, BrowserSessionRecord]:
    now = utc_now()
    context = EmployerSourceContext(
        application_id="app",
        job_id="job",
        profile_id="profile",
        workflow_id="workflow",
        source_workflow_id="workflow",
        source_run_id="source-run",
        source_session_id="source-session",
        source_fingerprint="source-fp",
        readiness_fingerprint="ready-fp",
        claims_fingerprint="claim-fp",
        document_version_id="doc-v1",
        document_sha256="d" * 64,
    )
    admission = EmployerHandoffAdmission(
        id="admission",
        context=context,
        target=BrowserObservedTarget(
            reference="r" * 43,
            origin="https://careers.example.com",
            display_url="https://careers.example.com/apply",
            fingerprint="f" * 64,
            source_sequence=1,
        ),
        control_key="apply",
        source_page_fingerprint="page",
        target_profile_name="private-profile",
        review_fingerprint="a" * 64,
        state="PREPARED",
        created_at=now,
        updated_at=now,
        expires_at=now + timedelta(minutes=5),
    )
    record = BrowserSessionRecord(
        id="target-session",
        workflow_id="workflow",
        engine=BrowserEngine.CHROMIUM,
        profile_name="private-profile",
        state=BrowserSessionState.STARTING,
        current_url=admission.target.display_url,
        allowed_origins=[admission.target.origin],
        observation=None,
        action_count=0,
        created_at=now,
        updated_at=now,
        user_data_dir="fixture-profile",
        artifact_dir="fixture-artifact",
        headless=True,
    )
    repo = EmployerHandoffRepository(session, SensitiveDataCipher(StaticKeyProvider(b"e" * 32)))
    repo.add_admission(admission)
    return repo, admission, record


def test_guard_and_consumption_commit_before_target_launch(session: Session) -> None:
    repo, admission, record = setup(session)
    repo.reserve_target(admission.id, record)
    assert repo.is_private_session(record.id)
    assert session.get(BrowserSessionRow, record.id) is not None
    assert repo.admission(admission.id).state == "LAUNCHING"
    with pytest.raises(EmployerHandoffConflictError):
        repo.reserve_target(admission.id, record.model_copy(update={"id": "second"}))
    assert session.get(BrowserSessionRow, "second") is None
    repo.finish_admission(admission.id, launched=False)
    assert repo.admission(admission.id).state == "UNCERTAIN"
    assert repo.is_private_session(record.id)
    with pytest.raises(EmployerHandoffConflictError):
        repo.finish_admission(admission.id, launched=True)


def test_mismatched_origin_cannot_create_unguarded_session(session: Session) -> None:
    repo, admission, record = setup(session)
    with pytest.raises(EmployerHandoffConflictError):
        repo.reserve_target(
            admission.id,
            record.model_copy(update={"allowed_origins": ["https://evil.example.com"]}),
        )
    assert session.get(BrowserSessionRow, record.id) is None
    assert not repo.is_private_session(record.id)
    assert repo.admission(admission.id).state == "PREPARED"


def test_admission_payload_is_encrypted_and_header_tampering_fails(session: Session) -> None:
    repo, admission, _ = setup(session)
    row = session.get(EmployerHandoffAdmissionRow, admission.id)
    assert row is not None
    assert "private-profile" not in row.encrypted_payload
    row.state = "LAUNCHED"
    session.commit()
    with pytest.raises(EmployerHandoffConflictError, match="integrity"):
        repo.admission(admission.id)


def test_sidecar_flags_cannot_remove_private_guard(session: Session) -> None:
    repo, admission, record = setup(session)
    repo.reserve_target(admission.id, record)
    row = session.get(EmployerTargetSessionRow, record.id)
    assert row is not None
    row.private_navigation = False
    row.requires_destination_binding = False
    session.commit()
    assert repo.is_private_session(record.id)


def test_bindings_are_revisioned_revocable_encrypted_and_compare_and_swap(session: Session) -> None:
    repo, admission, record = setup(session)
    repo.reserve_target(admission.id, record)
    repo.finish_admission(admission.id, launched=True)
    binding = EmployerDestinationBinding(
        id="binding",
        revision=1,
        status="PREPARED",
        admission_id=admission.id,
        context=admission.context,
        run_id="target-run",
        browser_session_id=record.id,
        destination_origin=admission.target.origin,
        destination_url_fingerprint="a" * 64,
        destination_target_fingerprint=admission.target.fingerprint,
        identity=EmployerJobIdentity(
            evidence_kind="EXPLICIT_REVIEW",
            employer="Example Employer",
            title="Engineer",
            job_identifier="42",
            evidence_fingerprint="e" * 64,
        ),
        account_context_fingerprint="c" * 64,
        browser_context_id="x" * 43,
        observation_sequence=1,
        page_fingerprint="target-fp",
        review_fingerprint="b" * 64,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    repo.save_binding(binding, expected_revision=None)
    active = binding.model_copy(update={"revision": 2, "status": "ACTIVE"})
    repo.save_binding(active, expected_revision=1)
    with pytest.raises(EmployerHandoffConflictError, match="concurrently"):
        repo.save_binding(active, expected_revision=1)
    assert repo.binding(binding.id).revision == 2
    revoked = active.model_copy(update={"revision": 3, "status": "REVOKED"})
    repo.save_binding(revoked, expected_revision=2)
    assert repo.binding_for_session(record.id) == revoked
    assert (
        session.scalar(select(func.count()).select_from(EmployerDestinationBindingRevisionRow)) == 3
    )
    rows = session.scalars(select(EmployerDestinationBindingRevisionRow)).all()
    assert all("Example Employer" not in row.encrypted_payload for row in rows)
