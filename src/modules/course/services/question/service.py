import secrets

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from common.clock import Calendar, day_number, shift
from common.enum import QuestionKind
from modules.course.bank import BANK
from modules.course.consts import (
    BLITZ_XP,
    CHOICES,
    COMMON_SECTION,
    DAILY_XP,
    ROTATION,
)
from modules.course.models import Question
from modules.course.program import course
from modules.course.schemas import Answer, Mistakes, Streak
from modules.course.services.blitz_set.service import BlitzSetService
from modules.course.services.person.service import PersonService
from modules.course.services.preferences.service import PreferencesService

from .repo import QuestionRepository


class QuestionService(SQLAlchemyAsyncRepositoryService[Question, QuestionRepository]):
    repository_type = QuestionRepository

    async def today(self, *, person_id: UUID | None, now: int) -> Calendar:
        return await PreferencesService(session=self.repository.session).local(person_id=person_id, now=now)

    async def streak(self, *, person_id: UUID, today: Calendar) -> int:
        last = await self.repository.last_daily(person_id)
        return (last.streak or 0) if last and last.period >= shift(day=today.day, days=-1) else 0

    async def mistakes(self, *, person_id: UUID, n: int) -> Mistakes:
        """Число ошибок и n-я из них, начиная с последней."""
        count = await self.count(Question.person_id == person_id, Question.correct == 0)
        return Mistakes(count=count, question=await self.repository.mistake(person_id=person_id, n=n))

    async def issue(self, *, person_id: UUID, kind: QuestionKind, now: int) -> Sequence[Question]:
        """Вопросы текущего периода. Повторный вызов возвращает те же самые.

        Пустой список — ученик не зачислен или вопросы следующего периода уже выданы в другом поясе.
        """
        today = await self.today(person_id=person_id, now=now)
        period = today.day if kind == QuestionKind.DAY else today.week
        person = await PersonService(session=self.repository.session).get_one_or_none(id=person_id)
        later = await self.exists(Question.person_id == person_id, Question.kind == kind, Question.period > period)
        if not person or person.step < 0 or later:
            return []
        issued = await self.repository.issued(person_id=person_id, kind=kind, period=period)
        if issued:
            return issued
        items: list[dict[str, Any]]
        if kind == QuestionKind.WEEK:
            section = COMMON_SECTION
            items = await BlitzSetService(session=self.repository.session).items(period)
        else:
            section = await self._daily_section(step=person.step, today=today)
            index = await self._pick_daily(person_id=person_id, section=section)
            items = [{"index": index, "q": BANK[section][index]}]
        return await self.create_many(
            [
                Question(
                    person_id=person_id,
                    kind=kind,
                    period=period,
                    slot=slot,
                    section=section,
                    number=item["index"],
                    body=await self._body(item["q"]),
                )
                for slot, item in enumerate(items)
            ],
        )

    async def check(self, *, person_id: UUID, token: str, choice: int | None, now: int) -> Answer | None:
        """None, если вопрос закрыт, чужой или ещё не открыт."""
        today = await self.today(person_id=person_id, now=now)
        question = await self.get_one_or_none(person_id=person_id, token=token)
        if not question or choice not in range(CHOICES):
            return None
        daily = question.kind == QuestionKind.DAY
        if question.period != (today.day if daily else today.week):
            return None
        if question.answered:
            return Answer(question=question, repeated=True)
        if not daily and question.slot != (await self.repository.blitz(person_id=person_id, week=today.week)).n:
            return None
        right = question.body["key"] == choice
        streak = await self.streak(person_id=person_id, today=today) + 1 if daily else 0
        reward = DAILY_XP + Streak(streak).bonus if daily else BLITZ_XP
        question.streak = streak
        question.xp = reward if right else 0
        question.choice = choice
        question.correct = int(right)
        question.answered = today.day
        return Answer(question=question, repeated=False)

    @staticmethod
    async def _body(row: list[str]) -> dict[str, Any]:
        prompt, correct, *wrong, note = row
        options = [correct, *wrong]
        secrets.SystemRandom().shuffle(options)
        return {"prompt": prompt, "options": options, "key": options.index(correct), "note": note}

    @staticmethod
    async def _daily_section(*, step: int, today: Calendar) -> str:
        """На собеседованиях и после трудоустройства разделы чередуются по дням."""
        section = course.code(step)
        return section if section in BANK else ROTATION[day_number(today.day) % len(ROTATION)]

    async def _pick_daily(self, *, person_id: UUID, section: str) -> int:
        """Сначала новые вопросы, затем случайный из самой давней трети."""
        seen = await self.repository.last_seen(person_id=person_id, section=section)
        pool = range(len(BANK[section]))
        fresh = [i for i in pool if i not in seen]
        if fresh:
            return secrets.choice(fresh)
        oldest = sorted(pool, key=seen.__getitem__)
        return secrets.choice(oldest[: max(1, len(oldest) // 3)])
