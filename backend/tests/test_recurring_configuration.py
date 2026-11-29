from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from job_apply_pro.api.routes.recurring_configuration import get_service
from job_apply_pro.config import get_settings
from job_apply_pro.domain.recurring_workflows import DailyWorkflowSchedule
from job_apply_pro.main import create_app
from job_apply_pro.services.recurring_configuration import RecurringConfigurationService
from job_apply_pro.storage.database import Base
from job_apply_pro.storage.models import CandidateProfileRow
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowRepository

PROFILE = UUID(int=1)
OTHER = UUID(int=2)


def policy(*, enabled: bool = True) -> DailyWorkflowSchedule:
    return DailyWorkflowSchedule(
        id=UUID(int=3), profile_id=PROFILE, enabled=enabled, time_zone="UTC", hour=8
    )


@pytest.fixture
def database(tmp_path: Path) -> Generator[Engine]:
    engine = create_engine(f"sqlite:///{(tmp_path / 'configuration.sqlite').as_posix()}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        for profile_id in (PROFILE, OTHER):
            session.add(
                CandidateProfileRow(
                    id=str(profile_id),
                    display_name="Synthetic",
                    encrypted_contact="fixture",
                    status="ACTIVE",
                    created_at=datetime.now(UTC),
                    updated_at=datetime.now(UTC),
                )
            )
        session.commit()
    yield engine
    engine.dispose()


@pytest.fixture
def client(database: Engine, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient]:
    monkeypatch.setenv("JAP_API_TOKEN", "synthetic-token")
    get_settings.cache_clear()
    app = create_app()
    service = RecurringConfigurationService(
        RecurringWorkflowRepository(sessionmaker(bind=database))
    )
    app.dependency_overrides[get_service] = lambda: service
    yield TestClient(app, headers={"X-Job-Apply-Pro-Token": "synthetic-token"})
    get_settings.cache_clear()


def url(profile: UUID = PROFILE) -> str:
    return f"/api/v1/recurring/profiles/{profile}"


def test_authentication_and_no_execution_route(client: TestClient) -> None:
    assert client.get(url(), headers={"X-Job-Apply-Pro-Token": "wrong"}).status_code == 401
    assert client.post(url() + "/run").status_code == 404


def test_configuration_roundtrip_revision_and_profile_scope(client: TestClient) -> None:
    initial = client.get(url()).json()
    assert initial == {
        "execution_available": False,
        "execution_mode": "OFFLINE_ONLY",
        "schedules": [],
        "budget": None,
        "summaries": [],
    }
    command = {"policy": policy().model_dump(mode="json"), "expected_revision": 0}
    assert client.post(url() + "/schedule", json=command).json()["revision"] == 1
    assert client.post(url() + "/schedule", json=command).status_code == 409
    assert client.post(url(OTHER) + "/schedule", json=command).status_code == 422
    assert len(client.get(url()).json()["schedules"]) == 1
    assert client.get(url(OTHER)).json()["schedules"] == []
    command["expected_revision"] = 1
    command["policy"] = policy(enabled=False).model_dump(mode="json")
    assert client.post(url() + "/schedule", json=command).json()["revision"] == 2
    assert client.get(url(UUID(int=999))).status_code == 404


def test_budget_cas_and_validation(client: TestClient) -> None:
    command = {"max_dispatches_per_utc_day": 5, "expected_revision": 0}
    assert client.post(url() + "/budget", json=command).status_code == 200
    assert client.post(url() + "/budget", json=command).status_code == 409
    assert client.get(url()).json()["budget"]["max_dispatches_per_utc_day"] == 5
    assert client.get(url(OTHER)).json()["budget"] is None
    for invalid in (-1, 101):
        assert (
            client.post(
                url() + "/budget", json={**command, "max_dispatches_per_utc_day": invalid}
            ).status_code
            == 422
        )
    policy_data = policy().model_dump(mode="json")
    policy_command = {"policy": policy_data, "expected_revision": 0}
    for field, invalid_policy in (("time_zone", "invalid/zone"), ("weekdays", []), ("hour", 24)):
        assert (
            client.post(
                url() + "/schedule",
                json={**policy_command, "policy": {**policy_data, field: invalid_policy}},
            ).status_code
            == 422
        )
