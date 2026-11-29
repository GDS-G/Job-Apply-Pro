from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from job_apply_pro.config import get_settings


def test_recurring_search_migration_additive_reversible_only_when_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{(tmp_path / 'recurring-search.db').as_posix()}"
    monkeypatch.setenv("JAP_DATABASE_URL", url)
    get_settings.cache_clear()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    engine = create_engine(url)
    try:
        command.upgrade(config, "20261107_0038")
        assert "recurring_search_grants" not in inspect(engine).get_table_names()
        command.upgrade(config, "20261107_0039")
        assert {"recurring_search_grants", "recurring_search_occurrences"} <= set(
            inspect(engine).get_table_names()
        )
        command.downgrade(config, "20261107_0038")
        command.upgrade(config, "20261107_0039")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO candidate_profiles "
                    "(id,display_name,encrypted_contact,status,created_at,updated_at) "
                    "VALUES ('fixture','Fixture','fixture','ACTIVE','2026-11-07','2026-11-07')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO recurring_search_grants "
                    "(id,profile_id,state,revision,encrypted_payload) "
                    "VALUES ('grant','fixture','PREVIEW',1,'fixture')"
                )
            )
        with pytest.raises(RuntimeError, match="must be preserved"):
            command.downgrade(config, "20261107_0038")
        assert "recurring_search_grants" in inspect(engine).get_table_names()
    finally:
        engine.dispose()
        get_settings.cache_clear()
