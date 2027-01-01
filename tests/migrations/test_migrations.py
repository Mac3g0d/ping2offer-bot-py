import sqlite3

from contextlib import closing
from pathlib import Path

import pytest

from pytest_alembic.tests import (
    test_single_head_revision,
    test_up_down_consistency,
    test_upgrade,
)

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from common.exceptions import ConfigError
from core.db import build_engine, upgrade_database
from modules.course.models import EarnedMedal
from modules.course.services import EarnedMedalService, PersonService
from modules.course.telegram import Sessions


__all__ = [
    "test_single_head_revision",
    "test_up_down_consistency",
    "test_upgrade",
]


@pytest.mark.usefixtures("old_revision")
async def test_outdated_database_is_copied_before_upgrade(outdated_path: Path) -> None:
    engine = build_engine(outdated_path)

    await upgrade_database(engine=engine, path=outdated_path)

    await engine.dispose()
    [copy] = outdated_path.parent.glob("backup-*-before-*.sqlite")
    with closing(sqlite3.connect(copy)) as connection:
        tables = connection.execute("SELECT name FROM sqlite_master").fetchall()
    assert tables == [("old_data",)], "копия сделана не до миграции"
    assert copy.stat().st_mode & 0o077 == 0, "копию могут прочитать другие пользователи"


async def test_current_database_is_not_copied(tmp_path: Path) -> None:
    path = tmp_path / "course.sqlite"
    engine = build_engine(path)
    await upgrade_database(engine=engine, path=path)

    await upgrade_database(engine=engine, path=path)

    await engine.dispose()
    assert not list(tmp_path.glob("backup-*")), "лишняя копия при обычном запуске"


async def test_database_of_previous_bot_is_refused(outdated_path: Path) -> None:
    engine = build_engine(outdated_path)

    with pytest.raises(ConfigError, match="прежний бот"):
        await upgrade_database(engine=engine, path=outdated_path)

    await engine.dispose()
    with closing(sqlite3.connect(outdated_path)) as connection:
        tables = connection.execute("SELECT name FROM sqlite_master").fetchall()
    assert tables == [("old_data",)], "чужая база изменена"


@pytest.mark.usefixtures("old_revision", "full_disk")
async def test_failed_copy_is_removed(outdated_path: Path) -> None:
    engine = build_engine(outdated_path)

    with pytest.raises(OSError, match="No space left"):
        await upgrade_database(engine=engine, path=outdated_path)

    await engine.dispose()
    assert not list(outdated_path.parent.glob("backup-*")), "осталась негодная копия"


@pytest.mark.usefixtures("old_revision")
async def test_failed_upgrade_changes_nothing(conflicting_path: Path) -> None:
    with closing(sqlite3.connect(conflicting_path)) as connection:
        before = list(connection.iterdump())
    engine = build_engine(conflicting_path)

    with pytest.raises(Exception, match="already exists"):
        await upgrade_database(engine=engine, path=conflicting_path)

    await engine.dispose()
    with closing(sqlite3.connect(conflicting_path)) as connection:
        assert list(connection.iterdump()) == before, "неудачная миграция изменила базу"
    assert not list(conflicting_path.parent.glob("backup-*")), "копии накапливаются при каждом перезапуске"


@pytest.mark.usefixtures("rebuild_person", "outdated_revision")
async def test_rebuilt_table_keeps_related_rows(
    async_engine: AsyncEngine,
    database_path: Path,
    earned_medal: EarnedMedal,
    sessions: Sessions,
) -> None:
    await upgrade_database(engine=async_engine, path=database_path)

    async with sessions.begin() as session:
        assert await EarnedMedalService(session=session).exists(id=earned_medal.id), "миграция удалила записи ученика"
        foreign_keys = await session.scalar(text("PRAGMA foreign_keys"))
    assert foreign_keys == 1, "внешние ключи остались выключены"


@pytest.mark.usefixtures("delete_people", "outdated_revision", "earned_medal")
async def test_broken_links_cancel_upgrade(async_engine: AsyncEngine, database_path: Path, sessions: Sessions) -> None:
    with pytest.raises(ConfigError, match="связи"):
        await upgrade_database(engine=async_engine, path=database_path)

    async with sessions.begin() as session:
        assert await PersonService(session=session).count() == 1, "изменения не отменены"
