from typing import Any
from uuid import UUID

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from common.clock import MOSCOW, Calendar, calendar
from common.enum import Mute
from modules.course.models import Preferences
from modules.course.services.person.service import PersonService
from modules.course.services.question.repo import QuestionRepository

from .repo import PreferencesRepository


class PreferencesService(SQLAlchemyAsyncRepositoryService[Preferences, PreferencesRepository]):
    repository_type = PreferencesRepository

    async def saved(self, person_id: UUID | None) -> Preferences | None:
        return None if person_id is None else await self.get_one_or_none(person_id=person_id)

    async def current(self, person_id: UUID | None) -> Preferences:
        """Настройки или значения по умолчанию, если ученик их не менял."""
        return await self.saved(person_id) or Preferences(zone=MOSCOW, muted=Mute.OFF, attempt=0, tries=0)

    async def change(self, *, person_id: UUID, **values: Any) -> None:
        """Ничего не делает, если ученика уже удалили: вопрос ему могли отправлять в этот момент."""
        if not await PersonService(session=self.repository.session).exists(id=person_id):
            return
        preferences = await self.saved(person_id)
        if not preferences:
            await self.create(Preferences(person_id=person_id, **values))
            return
        for name, value in values.items():
            setattr(preferences, name, value)

    async def local(self, *, person_id: UUID | None, now: int) -> Calendar:
        """Местное время ученика. Включает отложенную смену пояса, если её срок настал."""
        preferences = await self.current(person_id)
        today = calendar(ms=now, zone=preferences.zone)
        pending, until = preferences.pending, preferences.until_day
        if person_id is None or not pending or not until or today.day <= until:
            return today
        await self.change(person_id=person_id, zone=pending, pending=None, until_day=None, attempt=0, tries=0)
        return calendar(ms=now, zone=pending)

    async def set_zone(self, *, person_id: UUID, zone: str, now: int) -> bool:
        """True, если изменение отложено до полуночи по прежнему времени: иначе ученик получил бы второй вопрос за день."""
        today = await self.local(person_id=person_id, now=now)
        used = await QuestionRepository(session=self.repository.session).used_on(person_id=person_id, day=today.day)
        later = zone != today.zone and (used or today.day != calendar(ms=now, zone=zone).day)
        if later:
            await self.change(person_id=person_id, pending=zone, until_day=today.day)
        else:
            await self.change(person_id=person_id, zone=zone, pending=None, until_day=None, attempt=0, tries=0)
        return later

    async def set_muted(self, *, person_id: UUID, muted: Mute) -> None:
        await self.change(person_id=person_id, muted=muted, tries=0, attempt=0)

    async def unblock(self, person_id: UUID) -> None:
        """Ученик снова пишет боту. Возвращает рассылку, если он не отключал её сам."""
        if (await self.current(person_id)).muted == Mute.BLOCKED:
            await self.set_muted(person_id=person_id, muted=Mute.OFF)
