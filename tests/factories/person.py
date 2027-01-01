from itertools import count
from typing import Final

from polyfactory import Use
from polyfactory.pytest_plugin import register_fixture

from modules.course.models import Person
from tests.factories.base import BaseFactory


NUMBERS: Final = count(1000)


@register_fixture
class PersonFactory(BaseFactory[Person]):
    telegram_id = Use(lambda: next(NUMBERS))
    alias = Use(lambda: f"Ученик {next(NUMBERS)}")
    step = 0
    revision = 0
