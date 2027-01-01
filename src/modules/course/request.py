from dataclasses import dataclass
from typing import Any

from aiogram import Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State
from aiogram.types import User

from common.clock import Clock
from modules.course.board import BoardPublisher
from modules.course.forms import Form, open_form
from modules.course.models import Person
from modules.course.schemas import Screen
from modules.course.telegram import Sessions, notify, show


@dataclass(frozen=True)
class Request:
    """Кто обратился к боту и чем на это отвечать. person — снимок на момент обращения."""

    bot: Bot
    sessions: Sessions
    clock: Clock
    publisher: BoardPublisher
    context: FSMContext
    user: User
    owner_id: int
    person: Person | None
    form: Form | None = None

    @property
    def uid(self) -> int:
        return self.user.id

    @property
    def now(self) -> int:
        return self.clock()

    @property
    def is_teacher(self) -> bool:
        return self.uid == self.owner_id

    @property
    def student(self) -> Person:
        """Бросает LookupError у преподавателя и тех, кто не подавал заявку."""
        if self.person is None:
            raise LookupError(self.uid)
        return self.person

    @property
    def is_student(self) -> bool:
        return not self.is_teacher and self.person is not None and self.person.step >= 0

    async def reply(self, screen: Screen) -> None:
        await show(bot=self.bot, chat_id=self.uid, screen=screen)

    async def reply_stale(self) -> None:
        await self.reply(Screen("Данные изменились или действие устарело. Открой меню заново."))

    async def notify(self, *, chat_id: int, screen: Screen) -> bool:
        return await notify(bot=self.bot, chat_id=chat_id, screen=screen)

    async def open_form(self, state: State, **data: Any) -> str:
        return await open_form(context=self.context, state=state, now=self.now, **data)
