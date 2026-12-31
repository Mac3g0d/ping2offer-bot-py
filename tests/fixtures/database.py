from collections.abc import Iterator

import pytest

from ping2offer.course import Course
from ping2offer.db import Database, make_engine
from ping2offer.migrate import upgrade
from tests.constants import BOARD_POST, GROUP, ILYA, MONDAY, NEWCOMER, ROOT, TEACHER, TIMUR
from tests.factories import ModelFactory, PersonFactory
from tests.factories.models import DatabasePersistence


class Clock:
    """Управляемое время в миллисекундах."""

    def __init__(self) -> None:
        self.time = MONDAY

    def __call__(self) -> int:
        return self.time


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture(scope="session")
def course() -> Course:
    return Course.load(ROOT / "course.json")


@pytest.fixture
def empty_db(course: Course) -> Iterator[Database]:
    """База сразу после установки. Схему создают миграции, как на сервере."""
    engine = make_engine()
    upgrade(engine)
    db = Database(engine, course)
    ModelFactory.__sync_persistence__ = DatabasePersistence(db)
    yield db
    ModelFactory.__sync_persistence__ = None
    db.close()


@pytest.fixture
def db(empty_db: Database) -> Database:
    """Преподаватель, группа, ученики на 1.1 и 3.3, одна заявка."""
    empty_db.set("owner", TEACHER)
    empty_db.set("group", GROUP)
    empty_db.set("post", BOARD_POST)
    PersonFactory.create_sync(telegram_id=ILYA, alias="Илья", step=0)
    PersonFactory.create_sync(telegram_id=TIMUR, alias="Тимур", step=6)
    PersonFactory.create_sync(telegram_id=NEWCOMER, alias="Тест", step=-1)
    return empty_db
