from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from gridwise.config import get_settings


@pytest.fixture
def migrated_sqlite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    db_path = tmp_path / "migrated.db"
    monkeypatch.setenv("GRIDWISE_DATABASE_URL", f"sqlite+pysqlite:///{db_path}")
    get_settings.cache_clear()

    config = Config("alembic.ini")
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")

    yield db_path
    get_settings.cache_clear()


def test_migrations_create_expected_tables(migrated_sqlite: Path) -> None:
    engine = create_engine(f"sqlite+pysqlite:///{migrated_sqlite}")

    tables = set(inspect(engine).get_table_names())

    assert {
        "organizations",
        "users",
        "memberships",
        "api_keys",
        "alembic_version",
    } <= tables
