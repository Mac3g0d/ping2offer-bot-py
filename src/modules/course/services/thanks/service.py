from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from modules.course.models import Person, Thanks
from modules.course.services.person.service import PersonService
from modules.course.services.preferences.service import PreferencesService

from .repo import ThanksRepository


class ThanksService(SQLAlchemyAsyncRepositoryService[Thanks, ThanksRepository]):
    repository_type = ThanksRepository

    async def give(self, *, actor: Person, helper_telegram_id: int, now: int) -> bool:
        """False, если благодарить некого или в этом месяце пара уже учтена."""
        session = self.repository.session
        helper = await PersonService(session=session).by_telegram_id(helper_telegram_id)
        if not helper or helper.id == actor.id or helper.step < 0 or actor.step < 0:
            return False
        month = (await PreferencesService(session=session).local(person_id=helper.id, now=now)).month
        if await self.exists(actor_id=actor.id, helper_id=helper.id, month=month):
            return False
        await self.create(Thanks(actor_id=actor.id, helper_id=helper.id, month=month))
        return True
