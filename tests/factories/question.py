from polyfactory import Use
from polyfactory.pytest_plugin import register_fixture

from common.enum import QuestionKind
from modules.course.models import Question
from tests.consts import JANUARY_FIRST
from tests.factories.base import BaseFactory


@register_fixture
class QuestionFactory(BaseFactory[Question]):
    """Вопрос дня с верным ответом."""

    kind = QuestionKind.DAY
    period = JANUARY_FIRST
    slot = 0
    section = "1.1"
    number = 0
    token = Use(BaseFactory.__faker__.uuid4)
    body = Use(lambda: {"prompt": "Вопрос", "options": ["а", "б", "в"], "key": 0, "note": "Пояснение"})
    choice = 0
    correct = 1
    xp = 10
    streak = 1
    answered = JANUARY_FIRST
