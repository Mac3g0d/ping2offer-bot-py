import pytest

from common.enum import QuestionKind
from modules.course.models import Person, Question
from modules.course.schemas import Answer
from modules.course.services import QuestionService
from modules.course.telegram import Sessions
from tests.fixtures.database import FakeClock


class Student:
    """Отвечает на вопросы от имени ученика, каждый вызов — отдельная транзакция."""

    def __init__(self, *, sessions: Sessions, clock: FakeClock) -> None:
        self.sessions = sessions
        self.clock = clock

    async def questions(self, *, person: Person, kind: QuestionKind = QuestionKind.DAY) -> list[Question]:
        async with self.sessions.begin() as session:
            return list(await QuestionService(session=session).issue(person_id=person.id, kind=kind, now=self.clock()))

    async def answer(self, *, person: Person, question: Question, right: bool = True) -> Answer | None:
        key = question.body["key"]
        choice = key if right else (key + 1) % 3
        async with self.sessions.begin() as session:
            service = QuestionService(session=session)
            return await service.check(person_id=person.id, token=question.token, choice=choice, now=self.clock())

    async def answer_daily(self, *, person: Person, right: bool = True) -> Question:
        now = self.clock()
        async with self.sessions.begin() as session:
            service = QuestionService(session=session)
            [question] = await service.issue(person_id=person.id, kind=QuestionKind.DAY, now=now)
            choice = question.body["key"] if right else (question.body["key"] + 1) % 3
            answer = await service.check(person_id=person.id, token=question.token, choice=choice, now=now)
        assert answer is not None, "вопрос дня закрыт"
        return answer.question

    async def finish_blitz(self, *, person: Person, correct: int = 5) -> None:
        for i, question in enumerate(await self.questions(person=person, kind=QuestionKind.WEEK)):
            await self.answer(person=person, question=question, right=i < correct)


@pytest.fixture
def quiz(sessions: Sessions, clock: FakeClock) -> Student:
    return Student(sessions=sessions, clock=clock)
