from polyfactory.pytest_plugin import register_fixture

from modules.course.models import EarnedMedal
from tests.factories.base import BaseFactory


@register_fixture
class EarnedMedalFactory(BaseFactory[EarnedMedal]):
    shared = False
