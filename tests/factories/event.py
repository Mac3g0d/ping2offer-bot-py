from polyfactory.pytest_plugin import register_fixture

from common.enum import EventKind
from modules.course.models import Event
from tests.factories.base import BaseFactory


@register_fixture
class EventFactory(BaseFactory[Event]):
    kind = EventKind.STAGE
    detail = "0"
