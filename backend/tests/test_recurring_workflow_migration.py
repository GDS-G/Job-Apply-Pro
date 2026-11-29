from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from job_apply_pro.config import get_settings
from job_apply_pro.storage.models import CandidateProfileRow
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowRepository

TABLES = {
    "recurring_workflow_schedules",
    "recurring_workflow_budgets",
    "recurring_workflow_occurrences",
    "recurring_workflow_reservations",
}


@pytest.fixture
def migration_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Config]:
    backend = Path(__file__).resolve().parents[1]
    monkeypatch.setenv(
        "JAP_DATABASE_URL", f"sqlite:///{(tmp_path / 'migration.sqlite').as_posix()}"
    )
    get_settings.cache_clear()
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    yield config
    get_settings.cache_clear()


def test_additive_migration_and_empty_downgrade(migration_config: Config) -> None:
    command.upgrade(migration_config, "head")
    engine = create_engine(get_settings().database_url)
    assert set(inspect(engine).get_table_names()) >= TABLES
    with engine.connect() as connection:
        assert (
            connection.scalar(text("SELECT version_num FROM alembic_version"))
            == ScriptDirectory.from_config(migration_config).get_current_head()
        )
    engine.dispose()
    command.downgrade(migration_config, "20260915_0030")
    engine = create_engine(get_settings().database_url)
    assert not TABLES.intersection(inspect(engine).get_table_names())
    engine.dispose()


def test_upgrade_preserves_prior_candidate_and_refuses_history_loss(
    migration_config: Config,
) -> None:
    command.upgrade(migration_config, "20260915_0030")
    engine = create_engine(get_settings().database_url)
    now = datetime(2026, 10, 22, tzinfo=UTC)
    profile = UUID(int=1)
    with Session(engine) as session:
        session.add(
            CandidateProfileRow(
                id=str(profile),
                display_name="Synthetic retained profile",
                encrypted_contact="synthetic-unreadable-contact",
                status="ACTIVE",
                created_at=now,
                updated_at=now,
            )
        )
        session.commit()
    engine.dispose()
    command.upgrade(migration_config, "head")
    engine = create_engine(get_settings().database_url)
    repository = RecurringWorkflowRepository(sessionmaker(bind=engine))
    repository.set_profile_budget(profile, 0, expected_revision=0)
    with pytest.raises(RuntimeError, match="history prevents downgrade"):
        command.downgrade(migration_config, "20260915_0030")
    with engine.connect() as connection:
        assert (
            connection.scalar(
                text("SELECT display_name FROM candidate_profiles WHERE id=:id"),
                {"id": str(profile)},
            )
            == "Synthetic retained profile"
        )
        assert connection.scalar(text("SELECT daily_cap FROM recurring_workflow_budgets")) == 0
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "20261022_0031"
    assert set(inspect(engine).get_table_names()) >= TABLES
    engine.dispose()
