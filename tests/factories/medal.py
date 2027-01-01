from itertools import count
from typing import Final

from polyfactory import Use
from polyfactory.pytest_plugin import register_fixture

from modules.course.models import Medal
from tests.factories.base import BaseFactory


NUMBERS: Final = count(1000)


@register_fixture
class MedalFactory(BaseFactory[Medal]):
    topic = Use(lambda: f"Тема {next(NUMBERS)}")
    title = "Название"
    task = "Задача"
