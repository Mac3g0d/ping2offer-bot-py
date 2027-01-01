import pytest

from modules.course.models import Job, Person
from modules.course.program import course
from modules.course.screens.board import NAMES_PAGE
from tests.consts import ILYA, NEWCOMER, TIMUR
from tests.factories import JobFactory, PersonFactory


@pytest.fixture
async def ilya(person_factory: PersonFactory) -> Person:
    return await person_factory.create_async(telegram_id=ILYA, alias="Илья", step=0)


@pytest.fixture
async def timur(person_factory: PersonFactory) -> Person:
    return await person_factory.create_async(telegram_id=TIMUR, alias="Тимур", step=6)


@pytest.fixture
async def newcomer(person_factory: PersonFactory) -> Person:
    """Заявка без подтверждения."""
    return await person_factory.create_async(telegram_id=NEWCOMER, alias="Тест", step=-1)


@pytest.fixture
async def alumnus(person_factory: PersonFactory) -> Person:
    return await person_factory.create_async(telegram_id=ILYA, alias="Илья", step=course.employed)


@pytest.fixture
async def hidden_job(alumnus: Person, job_factory: JobFactory) -> Job:
    return await job_factory.create_async(person_id=alumnus.id)


@pytest.fixture
async def visible_job(alumnus: Person, job_factory: JobFactory) -> Job:
    return await job_factory.create_async(person_id=alumnus.id, visible=True)


@pytest.fixture
async def crowd(person_factory: PersonFactory) -> list[Person]:
    """Самые длинные подписи: полная страница имён на этапах 0 и 9 и по десять учеников на остальных."""
    steps = [step for step in range(course.employed + 1) for _ in range(NAMES_PAGE if step in {0, 9} else 10)]
    people = [person_factory.build(alias=f"@{i:031}", step=step) for i, step in enumerate(steps)]
    return await person_factory.__async_persistence__.save_many(people)
