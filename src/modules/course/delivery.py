import asyncio

from collections.abc import Awaitable, Callable

import structlog

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from sqlalchemy.ext.asyncio import AsyncSession

from common.clock import Clock, calendar
from common.enum import Mute, QuestionKind, SettingKey
from modules.course.consts import (
    RETRY_BASE_SECONDS,
    RETRY_MAX_POWER,
    RETRY_MAX_SECONDS,
    SEND_FROM,
    SEND_PAUSE_SECONDS,
    SEND_UNTIL,
)
from modules.course.models import Person
from modules.course.screens.quiz import question_screen
from modules.course.services import NominationService, PersonService, PreferencesService, SettingService
from modules.course.services.question.repo import QuestionRepository
from modules.course.telegram import TELEGRAM_ERRORS, Sessions, show


log = structlog.get_logger(__name__)


class DailyDelivery:
    """Под lock идёт отправка вопроса вместе с записью о ней."""

    def __init__(
        self,
        *,
        bot: Bot,
        sessions: Sessions,
        clock: Clock,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.bot = bot
        self.sessions = sessions
        self.clock = clock
        self.sleep = sleep
        self.lock = asyncio.Lock()

    async def run(self) -> None:
        """Подводит итоги месяца и рассылает вопросы тем, у кого наступило 10:00. Сбой на одном ученике не мешает остальным."""
        async with self.sessions.begin() as session:
            await NominationService(session=session).settle(self.clock())
            people = sorted(await PersonService(session=session).enrolled(), key=lambda person: person.telegram_id)
        for person in people:
            try:
                async with self.sessions.begin() as session:
                    due = await self._is_due(session=session, person=person)
                if not due:
                    continue
                async with self.lock:
                    pause = await self._deliver(person)
            except Exception as e:
                log.exception("question not delivered")
                pause = await self._postpone(person=person, error=e)
            if pause:
                await self.sleep(pause)
                return
            await self.sleep(SEND_PAUSE_SECONDS)

    async def _is_due(self, *, session: AsyncSession, person: Person) -> bool:
        now, service = self.clock(), PreferencesService(session=session)
        today = await service.local(person_id=person.id, now=now)
        preferences = await service.current(person.id)
        if not SEND_FROM <= today.time < SEND_UNTIL or preferences.muted:
            return False
        if (preferences.last_send or "") >= today.day or preferences.attempt > now:
            return False
        started = calendar(ms=await SettingService(session=session).number(SettingKey.QUIZ_STARTED), zone=today.zone)
        if started.day == today.day and started.time > SEND_FROM:
            return False
        last = await QuestionRepository(session=session).last_daily(person.id)
        if last and last.period >= today.day:
            await service.change(person_id=person.id, last_send=today.day, attempt=0, tries=0)
            return False
        return True

    async def _deliver(self, person: Person) -> int:
        """Сколько секунд ждать всей рассылке: больше нуля, если Telegram сообщил о превышении лимита."""
        now = self.clock()
        async with self.sessions.begin() as session:
            today = await PreferencesService(session=session).local(person_id=person.id, now=now)
            screen = await question_screen(session=session, person_id=person.id, kind=QuestionKind.DAY, now=now, auto=True)
        try:
            if screen:
                await show(bot=self.bot, chat_id=person.telegram_id, screen=screen)
        except TELEGRAM_ERRORS as e:
            return await self._postpone(person=person, error=e)
        async with self.sessions.begin() as session:
            await PreferencesService(session=session).change(person_id=person.id, last_send=today.day, attempt=0, tries=0)
        return 0

    async def _postpone(self, *, person: Person, error: Exception) -> int:
        pause = error.retry_after if isinstance(error, TelegramRetryAfter) else 0
        async with self.sessions.begin() as session:
            service = PreferencesService(session=session)
            preferences = await service.current(person.id)
            wait = pause or min(RETRY_MAX_SECONDS, RETRY_BASE_SECONDS * 2 ** min(RETRY_MAX_POWER, preferences.tries))
            await service.change(
                person_id=person.id,
                attempt=self.clock() + wait * 1000,
                tries=preferences.tries + 1,
                muted=Mute.BLOCKED if isinstance(error, TelegramForbiddenError) else preferences.muted,
            )
        return pause
