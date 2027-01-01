import sqlite3

from contextlib import closing
from pathlib import Path

import pytest

from pytest_alembic.tests import (
    test_single_head_revision,
    test_up_down_consistency,
    test_upgrade,
)

from core.db import build_engine, upgrade_database


__all__ = [
    "test_single_head_revision",
    "test_up_down_consistency",
    "test_upgrade",
]


async def test_outdated_database_is_copied_before_upgrade(outdated_path: Path) -> None:
    engine = build_engine(outdated_path)

    await upgrade_database(engine=engine, path=outdated_path)

    await engine.dispose()
    [copy] = outdated_path.parent.glob("backup-*-before-*.sqlite")
    with closing(sqlite3.connect(copy)) as connection:
        tables = connection.execute("SELECT name FROM sqlite_master").fetchall()
    assert tables == [("old_data",)], "копия сделана не до миграции"
    assert copy.stat().st_mode & 0o077 == 0, "копию могут прочитать другие пользователи"


async def test_current_database_is_not_copied(outdated_path: Path) -> None:
    engine = build_engine(outdated_path)
    await upgrade_database(engine=engine, path=outdated_path)

    await upgrade_database(engine=engine, path=outdated_path)

    await engine.dispose()
    assert len(list(outdated_path.parent.glob("backup-*"))) == 1, "лишняя копия при обычном запуске"


async def test_failed_upgrade_changes_nothing(conflicting_path: Path) -> None:
    with closing(sqlite3.connect(conflicting_path)) as connection:
        before = list(connection.iterdump())
    engine = build_engine(conflicting_path)

    with pytest.raises(Exception, match="already exists"):
        await upgrade_database(engine=engine, path=conflicting_path)

    await engine.dispose()
    with closing(sqlite3.connect(conflicting_path)) as connection:
        assert list(connection.iterdump()) == before, "неудачная миграция изменила базу"
