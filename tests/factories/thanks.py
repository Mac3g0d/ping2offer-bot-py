from polyfactory.pytest_plugin import register_fixture

from modules.course.models import Thanks
from tests.consts import JANUARY
from tests.factories.base import BaseFactory


@register_fixture
class ThanksFactory(BaseFactory[Thanks]):
    month = JANUARY
