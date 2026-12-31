"""Миграции: проверки pytest-alembic и перенос данных прежней версии."""

import sqlite3

import pytest
from alembic import command
from pytest_alembic.tests import (
    test_model_definitions_match_ddl,
    test_single_head_revision,
    test_up_down_consistency,
    test_upgrade,
)
from sqlalchemy import select

from ping2offer.cli import open_database
from ping2offer.db import make_engine
from ping2offer.migrate import alembic_config, upgrade
from ping2offer.models import Event
from ping2offer.quiz import Quiz
from ping2offer.settings import Settings

__all__ = [
    "test_model_definitions_match_ddl",
    "test_single_head_revision",
    "test_up_down_consistency",
    "test_upgrade",
]


def test_legacy_data_is_available_to_the_bot(legacy_file, clock):
    db = open_database(Settings())
    quiz = Quiz(db, clock)
    ilya, timur, newcomer = db.person(1), db.person(2), db.person(3)
    assert (ilya.alias, ilya.step, ilya.revision, ilya.created_at.timestamp()) == ("Илья", 9, 3, 1_700_000_000)
    assert newcomer.step == -1
    assert db.val("group") == "-100"
    assert "Илья — NOC Engineer" in db.board()
    assert db.job(ilya.id).token == "0f" * 16, "кнопка в старом сообщении должна работать"

    topics = [medal.topic for medal, _ in db.collection(None)]
    assert topics[:2] == ["Wi-Fi", "Своя"], "порядок каталога сохраняется"
    shared = {medal.topic: earned.shared for medal, earned in db.collection(ilya.id) if earned}
    assert shared == {"Wi-Fi": False, "Своя": True}
    with db.tx() as session:
        details = session.scalars(select(Event.detail).order_by(Event.id)).all()
    assert details == ["9", str(next(m.id for m, _ in db.collection(None) if m.topic == "Своя"))]

    assert (quiz.prefs(ilya.id).zone, quiz.prefs(ilya.id).muted) == ("Asia/Omsk", 1)
    assert quiz.awards.points(ilya.id, "2027-01").total == 50 + 2 * 20
    assert quiz.awards.points(timur.id, "2027-01").monthly == 15
    question, _ = quiz.check(timur.id, "token-2", 1)
    assert (question.correct, question.streak) == (1, 4)
    db.close()


def test_downgrade_restores_legacy_data(legacy_file, legacy_rows):
    engine = make_engine(legacy_file)
    upgrade(engine)
    with engine.begin() as connection:
        config = alembic_config()
        config.attributes["connection"] = connection
        command.downgrade(config, "0001")
    engine.dispose()
    # Номера медалей назначаются заново, а пустая дата заявки заменяется датой переноса.
    legacy = sqlite3.connect(legacy_file)
    for table in set(legacy_rows) - {"people", "medals", "earned", "events", "shares"}:
        rows = legacy.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()  # noqa: S608
        assert sorted(rows, key=str) == sorted(legacy_rows[table], key=str), table
    assert legacy.execute("SELECT id,alias,step,revision FROM people").fetchall() == [
        row[:4] for row in legacy_rows["people"]
    ]
    query = "SELECT e.person,m.topic,e.at FROM earned e JOIN medals m ON m.id=e.medal ORDER BY e.at"
    assert legacy.execute(query).fetchall() == [(1, "Своя", 1_700_000_200), (1, "Wi-Fi", 1_700_000_300)]
    legacy.close()


def test_failed_upgrade_changes_nothing(legacy_file):
    legacy = sqlite3.connect(legacy_file)
    legacy.execute("CREATE TABLE person(id)")  # помешает миграции на полпути
    before = list(legacy.iterdump())
    engine = make_engine(legacy_file)
    with pytest.raises(Exception, match="already exists"):
        upgrade(engine)
    engine.dispose()
    assert list(legacy.iterdump()) == before
    legacy.close()
