from uuid import UUID

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from modules.course.consts import SEND_FROM
from modules.course.models import Milestone
from modules.course.program import course
from modules.course.services.preferences.service import PreferencesService

from .repo import MilestoneRepository


class MilestoneService(SQLAlchemyAsyncRepositoryService[Milestone, MilestoneRepository]):
    repository_type = MilestoneRepository

    async def record(self, *, person_id: UUID, old: int, new: int, defense: bool, now: int) -> None:
        """Фиксирует защиты для номинаций. Ручная правка этапа защитой не считается.

        Зачисленный после 10:00 получит первый вопрос на следующий день.
        """
        preferences = PreferencesService(session=self.repository.session)
        today = await preferences.local(person_id=person_id, now=now)
        if old < 0:
            await preferences.change(person_id=person_id, last_send=today.day if today.time > SEND_FROM else None)
        events = []
        if defense and 0 <= old < course.interviews and new == old + 1:
            events += [f"pass-{old}", "first"]
        if new == course.employed and old >= 0:
            events.append("job")
        for event in events:
            if not await self.exists(person_id=person_id, event=event):
                await self.create(Milestone(person_id=person_id, event=event, day=today.day))
