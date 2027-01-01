from collections.abc import Sequence
from uuid import UUID

from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from sqlalchemy import Select, Subquery, and_, case, func, null, select, union_all

from common.enum import QuestionKind
from modules.course.consts import (
    ACCURACY_MIN_ANSWERS,
    ACCURACY_PERCENT,
    BLITZ_SIZE,
    INTERVIEW_XP,
    PERFECT_BLITZES,
    STREAK_GOAL_DAYS,
)
from modules.course.models import Interview, Milestone, Nomination, Person, Question, Thanks
from modules.course.schemas import Points, Score


class NominationRepository(SQLAlchemyAsyncRepository[Nomination]):
    model_type = Nomination

    async def first_defense(self, month: str) -> Sequence[UUID]:
        query = select(Milestone.person_id).where(Milestone.event == "first", Milestone.day.startswith(f"{month}-"))
        return (await self.session.scalars(query)).all()

    async def steady(self, month: str) -> Sequence[UUID]:
        query = self._daily(month).having(func.max(Question.streak) >= STREAK_GOAL_DAYS)
        return (await self.session.scalars(query)).all()

    async def accurate(self, month: str) -> Sequence[UUID]:
        enough = func.count() >= ACCURACY_MIN_ANSWERS
        precise = func.sum(Question.correct) * 100 >= func.count() * ACCURACY_PERCENT
        return (await self.session.scalars(self._daily(month).having(and_(enough, precise)))).all()

    async def blitz_experts(self, month: str) -> Sequence[UUID]:
        """Неделя на стыке месяцев относится к месяцу пятого ответа."""
        perfect = (
            select(Question.person_id)
            .where(Question.kind == QuestionKind.WEEK, Question.answered.is_not(None))
            .group_by(Question.person_id, Question.period)
            .having(
                func.count() == BLITZ_SIZE,
                func.sum(Question.correct) == BLITZ_SIZE,
                func.max(Question.answered).startswith(f"{month}-"),
            )
            .subquery()
        )
        query = select(perfect.c.person_id).group_by(perfect.c.person_id).having(func.count() >= PERFECT_BLITZES)
        return (await self.session.scalars(query)).all()

    async def xp_leaders(self, month: str) -> Sequence[UUID]:
        answered = Question.answered.startswith(f"{month}-")
        return await self._best(
            select(Question.person_id, func.coalesce(func.sum(Question.xp), 0)).where(answered).group_by(Question.person_id),
        )

    async def progress_leaders(self, month: str) -> Sequence[UUID]:
        passed = and_(Milestone.event.startswith("pass-"), Milestone.day.startswith(f"{month}-"))
        return await self._best(select(Milestone.person_id, func.count()).where(passed).group_by(Milestone.person_id))

    async def helpers(self, month: str) -> Sequence[UUID]:
        return await self._best(select(Thanks.helper_id, func.count()).where(Thanks.month == month).group_by(Thanks.helper_id))

    async def interview_leaders(self, month: str) -> Sequence[UUID]:
        return await self._best(select(Interview.person_id, Interview.n).where(Interview.month == month))

    async def points(self, *, person_id: UUID, month: str) -> Points:
        earned = self._earned()
        monthly = func.sum(case((earned.c.period == month, earned.c.xp), else_=0))
        query = select(func.sum(earned.c.xp), monthly).where(earned.c.person_id == person_id)
        total, this_month = (await self.session.execute(query)).one()
        return Points(total=total or 0, monthly=this_month or 0)

    async def scores(self, month: str | None) -> list[Score]:
        """Рейтинг за месяц или за всё время, только с ненулевым результатом."""
        earned = self._earned()
        total = func.sum(earned.c.xp)
        query = (
            select(Person.id, Person.alias, total)
            .join(earned, earned.c.person_id == Person.id)
            .where(Person.step >= 0)
            .group_by(Person.id)
            .having(total > 0)
            .order_by(total.desc(), Person.alias)
        )
        if month:
            query = query.where(earned.c.period == month)
        return [Score(person_id=person_id, alias=alias, xp=xp) for person_id, alias, xp in await self.session.execute(query)]

    @staticmethod
    def _daily(month: str) -> Select[UUID]:
        answered = Question.answered.startswith(f"{month}-")
        return select(Question.person_id).where(Question.kind == QuestionKind.DAY, answered).group_by(Question.person_id)

    async def _best(self, query: Select[UUID, int]) -> Sequence[UUID]:
        """Все, кто делит лучший результат выше нуля."""
        rows = (await self.session.execute(query)).all()
        top = max((n for _, n in rows), default=0)
        return [person_id for person_id, n in rows if n == top > 0]

    @staticmethod
    def _earned() -> Subquery:
        """Все начисления. Месяц есть только у ответов: бонусы идут в общий рейтинг."""
        return union_all(
            select(Question.person_id, func.substr(Question.answered, 1, 7).label("period"), Question.xp).where(
                Question.answered.is_not(None),
            ),
            select(Nomination.person_id, null(), Nomination.xp),
            select(Interview.person_id, null(), Interview.n * INTERVIEW_XP),
        ).subquery()
