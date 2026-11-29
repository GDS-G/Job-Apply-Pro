from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from job_apply_pro.config import get_settings


def test_employer_migration_is_additive_and_preserves_authority_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{(tmp_path / 'employer-migration.db').as_posix()}"
    monkeypatch.setenv("JAP_DATABASE_URL", url)
    get_settings.cache_clear()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    engine = create_engine(url)
    try:
        command.upgrade(config, "20261105_0032")
        before = [c["name"] for c in inspect(engine).get_columns("browser_sessions")]
        command.upgrade(config, "20261105_0033")
        command.upgrade(config, "20261105_0033")
        inspector = inspect(engine)
        assert before == [c["name"] for c in inspector.get_columns("browser_sessions")]
        tables = {
            "employer_handoff_admissions",
            "employer_target_sessions",
            "employer_destination_bindings",
            "employer_destination_binding_revisions",
        }
        assert tables <= set(inspector.get_table_names())
        assert {
            fk["referred_table"] for fk in inspector.get_foreign_keys("employer_target_sessions")
        } == {"browser_sessions", "employer_handoff_admissions"}
        command.downgrade(config, "20261105_0032")
        command.upgrade(config, "20261105_0033")
        with engine.begin() as connection:
            connection.execute(
                text("""INSERT INTO employer_handoff_admissions
                (id, application_id, source_run_id, source_session_id, state,
                 review_fingerprint, encrypted_payload, created_at, updated_at, expires_at)
                VALUES ('fixture','app','run','session','PREPARED',:fp,'ciphertext',
                        '2026-11-05','2026-11-05','2026-11-06')"""),
                {"fp": "a" * 64},
            )
        with pytest.raises(RuntimeError, match="history must be preserved"):
            command.downgrade(config, "20261105_0032")
        with engine.connect() as connection:
            assert (
                connection.scalar(text("SELECT encrypted_payload FROM employer_handoff_admissions"))
                == "ciphertext"
            )
    finally:
        engine.dispose()
        get_settings.cache_clear()
