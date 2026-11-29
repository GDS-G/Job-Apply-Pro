from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from job_apply_pro.api.routes.core import get_cipher
from job_apply_pro.config import get_settings
from job_apply_pro.domain.candidate import CandidateProfile, CandidateProfileCreate, ContactDetails
from job_apply_pro.main import create_app
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.security.keys import StaticKeyProvider
from job_apply_pro.services.core import CoreService
from job_apply_pro.storage.database import get_session
from job_apply_pro.storage.models import ApplicationRow, CandidateProfileRow
from job_apply_pro.storage.repositories import (
    ApplicationRepository,
    CandidateRepository,
    CheckpointRepository,
    JobRepository,
)


def _core(session: Session, cipher: SensitiveDataCipher) -> CoreService:
    return CoreService(
        CandidateRepository(session),
        JobRepository(session),
        ApplicationRepository(session),
        CheckpointRepository(session),
        cipher,
    )


def _profiles(session: Session, cipher: SensitiveDataCipher) -> list[CandidateProfile]:
    service = _core(session, cipher)
    profiles = [
        service.create_candidate(
            CandidateProfileCreate(
                display_name=label,
                contact=ContactDetails(
                    full_name="Synthetic private contact",
                    email="not-in-catalog@example.com",
                    phone="555-0100",
                    address="Synthetic private address",
                ),
            )
        )
        for label in ("First saved profile", "Profile without a workflow")
    ]
    created = datetime(2026, 10, 21, tzinfo=UTC)
    for index, profile in enumerate(profiles):
        stored = session.get(CandidateProfileRow, profile.id)
        assert stored is not None
        stored.created_at = created + timedelta(seconds=index)
    session.commit()
    return profiles


def _refuse_decryption(_envelope: str, *, context: str) -> dict[str, object]:
    raise AssertionError("A profile catalog must not decrypt contact data")


def test_catalog_recovers_profiles_without_workflows_from_another_session(session: Session) -> None:
    cipher = SensitiveDataCipher(StaticKeyProvider(b"p" * 32))
    profiles = _profiles(session, cipher)
    assert session.scalar(select(func.count(ApplicationRow.id))) == 0

    with Session(session.get_bind()) as reopened:
        summaries = CandidateRepository(reopened).list_summaries()

    assert [item.model_dump() for item in summaries] == [
        {"id": item.id, "display_name": item.display_name} for item in reversed(profiles)
    ]


def test_catalog_order_is_newest_first_with_stable_id_ties(session: Session) -> None:
    created = datetime(2026, 10, 21, tzinfo=UTC)
    for profile_id, timestamp in (
        ("older-profile", created - timedelta(days=1)),
        ("same-time-z", created),
        ("same-time-a", created),
    ):
        session.add(
            CandidateProfileRow(
                id=profile_id,
                display_name="Duplicate display label",
                encrypted_contact="Deliberately unreadable contact envelope",
                status="DRAFT",
                created_at=timestamp,
                updated_at=timestamp,
            )
        )
    session.commit()

    assert [item.id for item in CandidateRepository(session).list_summaries()] == [
        "same-time-a",
        "same-time-z",
        "older-profile",
    ]


def test_catalog_does_not_decrypt_or_return_contact_data(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    cipher = SensitiveDataCipher(StaticKeyProvider(b"q" * 32))
    profiles = _profiles(session, cipher)
    stored = session.get(CandidateProfileRow, profiles[1].id)
    assert stored is not None
    stored.encrypted_contact = "Deliberately unreadable contact envelope"
    session.commit()
    monkeypatch.setattr(cipher, "decrypt_json", _refuse_decryption)

    summaries = _core(session, cipher).list_candidates()

    assert [item.model_dump() for item in summaries] == [
        {"id": item.id, "display_name": item.display_name} for item in reversed(profiles)
    ]
    assert all(set(item.model_dump()) == {"id", "display_name"} for item in summaries)


@pytest.mark.parametrize("saved_profiles", [False, True])
def test_catalog_api_inherits_local_authentication_and_returns_only_picker_metadata(
    session: Session, monkeypatch: pytest.MonkeyPatch, saved_profiles: bool
) -> None:
    cipher = SensitiveDataCipher(StaticKeyProvider(b"r" * 32))
    profiles = _profiles(session, cipher) if saved_profiles else []
    if profiles:
        stored = session.get(CandidateProfileRow, profiles[1].id)
        assert stored is not None
        stored.encrypted_contact = "Deliberately unreadable contact envelope"
        session.commit()
    monkeypatch.setattr(cipher, "decrypt_json", _refuse_decryption)
    monkeypatch.setenv("JAP_API_TOKEN", "synthetic-catalog-token")
    get_settings.cache_clear()
    application = create_app()
    session_accesses = 0

    def override_session() -> Generator[Session]:
        nonlocal session_accesses
        session_accesses += 1
        yield session

    application.dependency_overrides[get_session] = override_session
    application.dependency_overrides[get_cipher] = lambda: cipher
    client = TestClient(application)
    try:
        for headers in ({}, {"X-Job-Apply-Pro-Token": "incorrect-test-token"}):
            response = client.get("/api/v1/candidates", headers=headers)
            assert response.status_code == 401
            assert response.json() == {"detail": "Local API authentication failed"}
        assert session_accesses == 0

        response = client.get(
            "/api/v1/candidates",
            headers={"X-Job-Apply-Pro-Token": "synthetic-catalog-token"},
        )
        assert response.status_code == 200
        assert response.json() == [
            {"id": item.id, "display_name": item.display_name} for item in reversed(profiles)
        ]
        assert session_accesses == 1
    finally:
        client.close()
        application.dependency_overrides.clear()
        get_settings.cache_clear()
