from collections.abc import Sequence
from uuid import UUID

from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from sqlalchemy import func, or_, select

from common.enum import QuestionKind
from modules.course.models import Question
from modules.course.schemas import Blitz, DailyTotals


class QuestionRepository(SQLAlchemyAsyncRepository[Question]):
    model_type = Question

    async def last_daily(self, person_id: UUID | None) -> Question | None:
        query = select(Question).where(
            Question.person_id == person_id,
            Question.kind == QuestionKind.DAY,
            Question.answered.is_not(None),
        )
        return await self.session.scalar(query.order_by(Question.period.desc()).limit(1))

    async def daily_totals(self, person_id: UUID) -> DailyTotals:
        query = select(func.count(), func.sum(Question.correct), func.max(Question.streak)).where(
            Question.person_id == person_id,
            Question.kind == QuestionKind.DAY,
            Question.answered.is_not(None),
        )
        answered, correct, best = (await self.session.execute(query)).one()
        return DailyTotals(answered=answered, correct=correct or 0, best_streak=best or 0)

    async def blitz(self, *, person_id: UUID, week: str) -> Blitz:
        query = select(func.count(), func.sum(Question.correct), func.sum(Question.xp)).where(
            Question.person_id == person_id,
            Question.kind == QuestionKind.WEEK,
            Question.period == week,
            Question.answered.is_not(None),
        )
        n, correct, xp = (await self.session.execute(query)).one()
        return Blitz(n=n, correct=correct or 0, xp=xp or 0)

    async def mistake(self, *, person_id: UUID, n: int) -> Question | None:
        query = select(Question).where(Question.person_id == person_id, Question.correct == 0)
        return await self.session.scalar(query.order_by(Question.answered.desc(), Question.id.desc()).limit(1).offset(n))

    async def used_on(self, *, person_id: UUID, day: str) -> bool:
        daily = (Question.kind == QuestionKind.DAY) & (Question.period == day)
        return await self.exists(Question.person_id == person_id, or_(Question.answered == day, daily))

    async def issued(self, *, person_id: UUID, kind: QuestionKind, period: str) -> Sequence[Question]:
        return await self.list(person_id=person_id, kind=kind, period=period, order_by=("slot", False))

    async def last_seen(self, *, person_id: UUID, section: str) -> dict[int, str]:
        """Номер вопроса дня и последняя дата, когда он был выдан."""
        query = select(Question.number, func.max(Question.period)).where(
            Question.person_id == person_id,
            Question.kind == QuestionKind.DAY,
            Question.section == section,
        )
        rows = await self.session.execute(query.group_by(Question.number))
        return {number: period for number, period in rows}  # noqa: C416
