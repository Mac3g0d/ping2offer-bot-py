from collections.abc import Callable
from uuid import UUID

import pytest

from ping2offer.awards import Awards
from ping2offer.db import Database
from ping2offer.models import Person, Question
from ping2offer.quiz import Quiz
from tests.fixtures.database import Clock

type Answer = Callable[..., tuple[Question, bool] | None]


@pytest.fixture
def quiz(db: Database, clock: Clock) -> Quiz:
    return Quiz(db, clock)


@pytest.fixture
def awards(quiz: Quiz) -> Awards:
    return quiz.awards


@pytest.fixture
def answer(quiz: Quiz) -> Answer:
    """Отвечает на вопрос верно или неверно."""

    def check(person: Person, question: Question, right: bool = True) -> tuple[Question, bool] | None:
        key = question.body["key"]
        return quiz.check(person.id, question.token, key if right else (key + 1) % 3)

    return check


@pytest.fixture
def total(quiz: Quiz, awards: Awards) -> Callable[[Person], int]:
    """XP ученика за всё время."""
    return lambda person: awards.points(person.id, quiz.local(person.id).month).total


@pytest.fixture
def monthly(quiz: Quiz, awards: Awards) -> Callable[[Person], int]:
    """XP ученика за текущий месяц."""
    return lambda person: awards.points(person.id, quiz.local(person.id).month).monthly


@pytest.fixture
def kinds(awards: Awards) -> Callable[[UUID], list[str]]:
    """Полученные номинации."""
    return lambda person_id: [n.kind for n in awards.history(person_id)]
