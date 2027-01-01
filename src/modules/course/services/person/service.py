from collections.abc import Sequence
from uuid import UUID

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService
from aiogram.types import User

from common.enum import EventKind
from common.text import telegram_alias
from modules.course.consts import PENDING
from modules.course.models import Event, Job, Person
from modules.course.program import course
from modules.course.services.event.service import EventService
from modules.course.services.job.service import JobService
from modules.course.services.setting.service import SettingService

from .repo import PersonRepository


class PersonService(SQLAlchemyAsyncRepositoryService[Person, PersonRepository]):
    repository_type = PersonRepository

    async def by_telegram_id(self, telegram_id: int | None) -> Person | None:
        return None if telegram_id is None else await self.get_one_or_none(telegram_id=telegram_id)

    async def enrolled(self) -> Sequence[Person]:
        return await self.list(Person.step >= 0, order_by=("alias", False))

    async def pending(self) -> Sequence[Person]:
        return await self.list(Person.step == PENDING, order_by=("alias", False))

    async def propose_alias(self, user: User) -> str:
        """Свободная подпись для карты по текущему профилю Telegram."""
        taken = [person.alias for person in await self.list(Person.telegram_id != user.id)]
        return telegram_alias(username=user.username, first_name=user.first_name, taken_aliases=taken)

    async def rename(self, *, person_id: UUID, alias: str) -> None:
        person = await self.get(person_id)
        person.alias = alias
        person.revision += 1
        if person.step >= 0:
            await SettingService(session=self.repository.session).mark_board_dirty()

    async def remove(self, person_id: UUID) -> None:
        await self.delete_where(Person.id == person_id)
        await SettingService(session=self.repository.session).mark_board_dirty()

    async def set_job(self, *, person_id: UUID, title: str | None) -> Job | None:
        """Без title удаляет должность. Кнопки, показанные до изменения, перестают действовать."""
        jobs = JobService(session=self.repository.session)
        person = await self.get(person_id)
        person.revision += 1
        if title is None:
            await jobs.drop(person_id)
            return None
        return await jobs.assign(person_id=person_id, title=title)

    async def move(self, *, person_id: UUID, revision: int | None, step: int | None) -> bool:
        """False, если этапа нет или запись изменилась с момента показа кнопки."""
        session = self.repository.session
        person = await self.get_one_or_none(id=person_id)
        if person is None or step is None or not course.has_step(step) or person.revision != revision or person.step == step:
            return False
        person.step = step
        person.revision += 1
        if step != course.employed:
            await JobService(session=session).drop(person_id)
        await EventService(session=session).create(Event(person_id=person_id, kind=EventKind.STAGE, detail=str(step)))
        await SettingService(session=session).mark_board_dirty()
        return True
