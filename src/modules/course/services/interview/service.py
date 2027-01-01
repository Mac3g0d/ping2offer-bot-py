from uuid import UUID

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from common.clock import KALININGRAD, calendar
from modules.course.models import Interview

from .repo import InterviewRepository


class InterviewService(SQLAlchemyAsyncRepositoryService[Interview, InterviewRepository]):
    repository_type = InterviewRepository

    async def monthly(self, *, person_id: UUID, month: str) -> int:
        interview = await self.get_one_or_none(person_id=person_id, month=month)
        return interview.n if interview else 0

    async def total(self, person_id: UUID) -> int:
        return sum(interview.n for interview in await self.list(person_id=person_id))

    async def confirm(self, *, person_id: UUID, month: str, n: int, now: int) -> bool:
        """False, если итоги месяца уже подведены."""
        if month < calendar(ms=now, zone=KALININGRAD).month or n < 0:
            return False
        interview = await self.get_one_or_none(person_id=person_id, month=month)
        if interview:
            interview.n = n
        else:
            await self.create(Interview(person_id=person_id, month=month, n=n))
        return True
