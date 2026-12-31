import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from pytest_alembic.config import Config
from sqlalchemy import Engine

from ping2offer.db import make_engine
from ping2offer.migrate import alembic_config as package_config
from ping2offer.migrations.legacy import DDL

BODY = json.dumps({"prompt": "Вопрос?", "options": ["а", "б", "в"], "key": 1, "note": "Потому что."})

LEGACY_ROWS = {
    "settings": [
        ("owner", "901"),
        ("group", "-100"),
        ("awards_from", "2026-12"),
        ("awards_cursor", "2027-01"),
        ("zones_ru_v1", "1"),
    ],
    "people": [(1, "Илья", 9, 3, 1_700_000_000), (2, "Тимур", 0, 1, 1_700_000_100), (3, "Тест", -1, 0, None)],
    "medals": [(1, "Wi-Fi", "Повелитель волн", "Настроить точку."), (7, "Своя", "Название", "Задача")],
    "jobs": [(1, "NOC Engineer", 1, "0f" * 16)],
    "earned": [(1, 7, 1_700_000_200), (1, 1, 1_700_000_300)],
    "events": [(1, "stage", "9", 1_700_000_050), (1, "medal", "7", 1_700_000_200)],
    "badges": [(1, "🥉 Коллекционер")],
    "shares": [(1, 7)],
    "prefs": [(1, "Asia/Omsk", None, None, None, 1, "2027-01-03", 0, 0)],
    "quiz": [
        (2, "day", "2027-01-03", 0, "1.1", 5, "token-1", BODY, 1, 1, 15, 3, "2027-01-03"),
        (2, "day", "2027-01-04", 0, "1.1", 6, "token-2", BODY, None, None, None, None, None),
    ],
    "blitz_sets": [("2027-01-04", json.dumps([{"index": 4, "q": ["Вопрос?", "а", "б", "в", "Потому что."]}]))],
    "gratitude": [(2, 1, "2026-12")],
    "milestones": [(2, "first", "2027-01-02")],
    "interviews": [(1, "2026-12", 2)],
    "nominations": [(1, "2026-12", "help", 50)],
}


@pytest.fixture
def alembic_config() -> Config:
    return Config(alembic_config=package_config())


@pytest.fixture
def alembic_engine() -> Iterator[Engine]:
    engine = make_engine()
    yield engine
    engine.dispose()


@pytest.fixture
def legacy_rows() -> dict[str, list[tuple]]:
    return LEGACY_ROWS


@pytest.fixture
def legacy_file(workdir: Path) -> Path:
    """База, которую оставил на сервере бот на Node.js."""
    path = workdir / "data/course.sqlite"
    path.parent.mkdir()
    connection = sqlite3.connect(path)
    for statement in DDL:
        connection.execute(statement)
    for table, rows in LEGACY_ROWS.items():
        marks = ",".join("?" * len(rows[0]))
        connection.executemany(f"INSERT INTO {table} VALUES({marks})", rows)
    connection.commit()
    connection.close()
    return path
