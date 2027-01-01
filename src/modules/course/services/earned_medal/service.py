from uuid import UUID

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from common.enum import EventKind
from modules.course.consts import COLLECTION_BADGES, FULL_COLLECTION_BADGE
from modules.course.models import EarnedMedal, Event, Medal
from modules.course.services.badge.service import BadgeService
from modules.course.services.event.service import EventService
from modules.course.services.medal.service import MedalService

from .repo import EarnedMedalRepository


class EarnedMedalService(SQLAlchemyAsyncRepositoryService[EarnedMedal, EarnedMedalRepository]):
    repository_type = EarnedMedalRepository

    async def find(self, *, person_id: UUID, medal_id: UUID) -> EarnedMedal | None:
        return await self.get_one_or_none(person_id=person_id, medal_id=medal_id)

    async def collection(self, person_id: UUID | None) -> list[tuple[Medal, EarnedMedal | None]]:
        """Весь каталог с отметками о получении."""
        medals = await MedalService(session=self.repository.session).list(order_by=("id", False))
        owned = {item.medal_id: item for item in await self.list(person_id=person_id)} if person_id else {}
        return [(medal, owned.get(medal.id)) for medal in medals]

    async def award(self, *, person_id: UUID, medal_id: UUID) -> bool:
        """Выдаёт медаль и знаки за размер коллекции. False, если уже выдана."""
        session = self.repository.session
        if await self.find(person_id=person_id, medal_id=medal_id):
            return False
        await self.create(EarnedMedal(person_id=person_id, medal_id=medal_id))
        collected = await self.count(EarnedMedal.person_id == person_id)
        catalog = await MedalService(session=session).count()
        for limit, title in (*COLLECTION_BADGES, (catalog, FULL_COLLECTION_BADGE)):
            if collected >= limit:
                await BadgeService(session=session).grant(person_id=person_id, title=title)
        await EventService(session=session).create(Event(person_id=person_id, kind=EventKind.MEDAL, detail=str(medal_id)))
        return True
