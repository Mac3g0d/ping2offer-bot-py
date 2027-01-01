from sqlalchemy.ext.asyncio import AsyncSession

from common.clock import KALININGRAD, calendar
from common.enum import SettingKey
from common.exceptions import ConfigError
from modules.course.models import Person
from modules.course.schemas import Course
from modules.course.services.medal.service import MedalService
from modules.course.services.nomination.service import NominationService
from modules.course.services.person.service import PersonService
from modules.course.services.setting.service import SettingService


class SetupService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def prepare(self, *, course: Course, now: int) -> None:
        """Сверяет базу с программой курса и запоминает момент первого запуска: в этот день вопросы не рассылаются.

        Бросает ConfigError, если структура этапов изменилась после зачисления учеников.
        """
        settings = SettingService(session=self.session)
        saved = await settings.text(SettingKey.STAGE_CODES)
        if saved and saved != course.codes and await PersonService(session=self.session).exists(Person.step >= 0):
            msg = "Для смены структуры спринтов после зачисления нужен перенос этапов."
            raise ConfigError(msg)
        await settings.put(key=SettingKey.STAGE_CODES, value=course.codes)
        for topic, title, task in course.medals:
            await MedalService(session=self.session).add(topic=topic, title=title, task=task)
        await settings.put_default(key=SettingKey.QUIZ_STARTED, value=now)
        await settings.put_default(key=SettingKey.AWARDS_FROM, value=calendar(ms=now, zone=KALININGRAD).month)
        await NominationService(session=self.session).settle(now)
