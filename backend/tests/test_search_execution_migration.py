from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session, sessionmaker

from job_apply_pro.config import get_settings
from job_apply_pro.domain.search_execution import SearchOpenCommand
from job_apply_pro.domain.search_policy import SearchPolicyReference
from job_apply_pro.storage.models import CandidateProfileRow
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository
from test_search_execution import setup
from test_search_policy import PROFILE, policy


def test_search_execution_migration_is_additive_and_preserves_retained_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{(tmp_path / 'search-execution-migration.db').as_posix()}"
    monkeypatch.setenv("JAP_DATABASE_URL", url)
    get_settings.cache_clear()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    engine = create_engine(url)
    try:
        command.upgrade(config, "20261105_0035")
        assert "candidate_search_executions" not in inspect(engine).get_table_names()
        command.upgrade(config, "20261105_0036")
        command.upgrade(config, "20261105_0036")
        columns = {c["name"] for c in inspect(engine).get_columns("candidate_search_executions")}
        assert columns == {
            "id",
            "profile_id",
            "policy_id",
            "policy_revision",
            "workflow_id",
            "browser_session_id",
            "state",
            "revision",
            "encrypted_payload",
            "created_at",
            "updated_at",
        }
        command.downgrade(config, "20261105_0035")
        command.upgrade(config, "20261105_0036")
        now = datetime.now(UTC)
        with Session(engine) as session:
            session.add(
                CandidateProfileRow(
                    id=str(PROFILE),
                    display_name="Synthetic",
                    encrypted_contact="synthetic",
                    status="ACTIVE",
                    created_at=now,
                    updated_at=now,
                )
            )
            session.commit()
        service, browser = setup(SearchPolicyRepository(sessionmaker(bind=engine)))
        preview = service.preview_open(
            PROFILE,
            SearchOpenCommand(reference=SearchPolicyReference(policy_id=policy().id, revision=1)),
        )
        assert browser.opens == 0
        with pytest.raises(RuntimeError, match="explicitly preserved"):
            command.downgrade(config, "20261105_0035")
        assert service.repository.get(PROFILE, preview.id).state == "PREPARED"
    finally:
        engine.dispose()
        get_settings.cache_clear()
