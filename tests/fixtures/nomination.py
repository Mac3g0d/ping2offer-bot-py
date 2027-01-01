import pytest

from modules.course.models import Nomination, Person
from tests.factories import NominationFactory


@pytest.fixture
async def nomination(ilya: Person, nomination_factory: NominationFactory) -> Nomination:
    """Номинация Ильи за январь."""
    return await nomination_factory.create_async(person_id=ilya.id)
