import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
from pytest_alembic.config import Config
from sqlalchemy import Engine

from ping2offer.db import make_engine
from ping2offer.migrate import alembic_config as package_config


@pytest.fixture
def alembic_config() -> Config:
    return Config(alembic_config=package_config())


@pytest.fixture
def alembic_engine() -> Iterator[Engine]:
    engine = make_engine()
    yield engine
    engine.dispose()


@pytest.fixture
def outdated_engine(tmp_path: Path) -> Iterator[Engine]:
    """Непустая база, к которой ещё не применены миграции."""
    path = tmp_path / "course.sqlite"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE old_data(value TEXT)")
        connection.execute("INSERT INTO old_data VALUES('важное')")
        connection.commit()
    engine = make_engine(path)
    yield engine
    engine.dispose()
