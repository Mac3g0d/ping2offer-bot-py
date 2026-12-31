import pytest

from ping2offer.course import Course
from ping2offer.db import Database
from ping2offer.models import Medal, Person
from tests.constants import ILYA, NEWCOMER, TIMUR


@pytest.fixture
def ilya(db: Database) -> Person:
    """Ученик на этапе 1.1."""
    return db.person(ILYA)


@pytest.fixture
def timur(db: Database) -> Person:
    """Ученик на этапе 3.3."""
    return db.person(TIMUR)


@pytest.fixture
def newcomer(db: Database) -> Person:
    """Заявка без подтверждения."""
    return db.person(NEWCOMER)


@pytest.fixture
def alumnus(db: Database, course: Course, ilya: Person) -> Person:
    """Илья после трудоустройства."""
    db.move(ilya.id, ilya.revision, course.employed)
    return db.person(ILYA)


@pytest.fixture
def medal(db: Database) -> Medal:
    """Первая медаль каталога."""
    return db.collection(None)[0][0]
