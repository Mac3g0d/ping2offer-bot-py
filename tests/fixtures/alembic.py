import sqlite3

from contextlib import closing
from pathlib import Path

import pytest

from pytest_alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncEngine

from core.db import alembic_config as project_config
from core.db import build_engine


@pytest.fixture
def alembic_config() -> Config:
    return Config(alembic_config=project_config())


@pytest.fixture
async def alembic_engine(tmp_path: Path) -> AsyncEngine:
    return build_engine(tmp_path / "empty.sqlite")


@pytest.fixture
def outdated_path(tmp_path: Path) -> Path:
    """Непустая база, к которой ещё не применены миграции."""
    path = tmp_path / "course.sqlite"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE old_data(value TEXT)")
        connection.execute("INSERT INTO old_data VALUES('важное')")
        connection.commit()
    return path


@pytest.fixture
def conflicting_path(outdated_path: Path) -> Path:
    """Таблица person помешает миграции на полпути."""
    with closing(sqlite3.connect(outdated_path)) as connection:
        connection.execute("CREATE TABLE person(id)")
        connection.commit()
    return outdated_path
