import pytest

from sqlalchemy import select

from modules.course.models import EarnedMedal, Medal, Person
from modules.course.telegram import Sessions
from tests.factories import EarnedMedalFactory


@pytest.fixture
async def medal(sessions: Sessions) -> Medal:
    """Первая медаль каталога из course.json."""
    async with sessions.begin() as session:
        return (await session.scalars(select(Medal).order_by(Medal.id).limit(1))).one()


@pytest.fixture
async def earned_medal(medal: Medal, ilya: Person, earned_medal_factory: EarnedMedalFactory) -> EarnedMedal:
    return await earned_medal_factory.create_async(person_id=ilya.id, medal_id=medal.id)
