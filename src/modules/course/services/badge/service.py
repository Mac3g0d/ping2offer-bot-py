from collections.abc import Sequence
from uuid import UUID

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from modules.course.models import Badge

from .repo import BadgeRepository


class BadgeService(SQLAlchemyAsyncRepositoryService[Badge, BadgeRepository]):
    repository_type = BadgeRepository

    async def titles(self, person_id: UUID) -> Sequence[str]:
        return [badge.title for badge in await self.list(person_id=person_id, order_by=("title", False))]

    async def grant(self, *, person_id: UUID, title: str) -> None:
        if not await self.exists(person_id=person_id, title=title):
            await self.create(Badge(person_id=person_id, title=title))
