"""Миграции: проверки pytest-alembic, копия базы и откат при ошибке."""

import sqlite3
from contextlib import closing

import pytest
from pytest_alembic.tests import (
    test_model_definitions_match_ddl,
    test_single_head_revision,
    test_up_down_consistency,
    test_upgrade,
)

from ping2offer.migrate import upgrade

__all__ = [
    "test_model_definitions_match_ddl",
    "test_single_head_revision",
    "test_up_down_consistency",
    "test_upgrade",
]


def test_existing_database_is_copied_once_before_upgrade(tmp_path, outdated_engine):
    upgrade(outdated_engine, backup_dir=tmp_path)
    upgrade(outdated_engine, backup_dir=tmp_path)
    [copy] = tmp_path.glob("backup-*-before-*.sqlite")
    assert copy.stat().st_mode & 0o077 == 0
    with closing(sqlite3.connect(copy)) as connection:
        assert connection.execute("SELECT * FROM old_data").fetchall() == [("важное",)]
        assert len(connection.execute("SELECT * FROM sqlite_master").fetchall()) == 1


def test_failed_upgrade_changes_nothing(tmp_path, outdated_engine):
    with closing(sqlite3.connect(outdated_engine.url.database)) as connection:
        connection.execute("CREATE TABLE person(id)")  # помешает миграции на полпути
        before = list(connection.iterdump())
        with pytest.raises(Exception, match="already exists"):
            upgrade(outdated_engine, backup_dir=tmp_path)
        assert list(connection.iterdump()) == before
