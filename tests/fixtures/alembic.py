import asyncio
import errno
import sqlite3

from contextlib import closing
from pathlib import Path

import pytest

from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from pytest_alembic.config import Config
from sqlalchemy import Connection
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
    """Непустая база без версии схемы."""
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


@pytest.fixture
def old_revision(monkeypatch: pytest.MonkeyPatch) -> None:
    """Непустая база считается созданной этим ботом: прежней ревизии в проекте пока нет."""
    monkeypatch.setattr("core.db.migrate._inspect", lambda _: ("0000", True))


@pytest.fixture
def full_disk(monkeypatch: pytest.MonkeyPatch) -> None:
    """Место кончилось, когда файл копии уже создан."""

    async def copy(*, source: Path, target: Path) -> None:  # noqa: ARG001
        await asyncio.to_thread(target.touch)
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr("core.db.migrate.copy_database", copy)


@pytest.fixture
async def outdated_revision(async_engine: AsyncEngine) -> None:
    """Готовая база, которая считает себя отставшей на одну миграцию."""
    async with async_engine.begin() as connection:
        await connection.exec_driver_sql("UPDATE alembic_version SET version_num = '0000'")


@pytest.fixture
def rebuild_person(monkeypatch: pytest.MonkeyPatch) -> None:
    """Вместо миграций пересоздаёт таблицу person, как это делает пакетный режим Alembic."""

    def upgrade(connection: Connection) -> None:
        with Operations(MigrationContext.configure(connection)).batch_alter_table("person", recreate="always"):
            pass

    monkeypatch.setattr("core.db.migrate._upgrade", upgrade)


@pytest.fixture
def delete_people(monkeypatch: pytest.MonkeyPatch) -> None:
    """Вместо миграций удаляет учеников и оставляет их записи без владельца."""

    def upgrade(connection: Connection) -> None:
        connection.exec_driver_sql("DELETE FROM person")

    monkeypatch.setattr("core.db.migrate._upgrade", upgrade)
