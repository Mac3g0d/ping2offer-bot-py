from polyfactory.pytest_plugin import register_fixture

from common.enum import NominationKind
from modules.course.models import Nomination
from tests.consts import JANUARY
from tests.factories.base import BaseFactory


@register_fixture
class NominationFactory(BaseFactory[Nomination]):
    month = JANUARY
    kind = NominationKind.HELP
    xp = 50
