from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Any

from aiogram import BaseMiddleware
from aiogram.enums import ChatType
from aiogram.types import CallbackQuery, Message, TelegramObject

from common.enum import SettingKey
from modules.course.filters import Args
from modules.course.forms import read_form
from modules.course.request import Request
from modules.course.services import PersonService, PreferencesService, SettingService
from modules.course.telegram import TELEGRAM_ERRORS


type Handler = Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]]


class RequestMiddleware(BaseMiddleware):
    """Собирает Request. Сообщения ботов и события без отправителя дальше не идут, кроме переноса группы.

    В личном чате кнопка или команда закрывает открытую форму. Кнопка её ещё видит, а команда не считается вводом в форму.
    """

    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        if not isinstance(event, Message | CallbackQuery):
            return await handler(event, data)
        if isinstance(event, Message) and event.migrate_to_chat_id:
            return await handler(event, data)
        message = event if isinstance(event, Message) else event.message
        if message is None or event.from_user is None or event.from_user.is_bot:
            return None
        private = message.chat.type == ChatType.PRIVATE
        if isinstance(event, CallbackQuery):
            with suppress(*TELEGRAM_ERRORS):
                await event.answer()

        sessions, clock, context = data["sessions"], data["clock"], data["state"]
        async with sessions.begin() as session:
            owner_id = await SettingService(session=session).number(SettingKey.OWNER)
            person = await PersonService(session=session).by_telegram_id(event.from_user.id)
            if person and private:
                await PreferencesService(session=session).unblock(person.id)
        form = await read_form(context=context, now=clock()) if private else None
        command = isinstance(event, Message) and (event.text or "").startswith("/")
        if private and (isinstance(event, CallbackQuery) or command):
            await context.clear()
        data["raw_state"] = form.state if form and not command else None
        data["request"] = Request(
            bot=data["bot"],
            sessions=sessions,
            clock=clock,
            publisher=data["publisher"],
            context=context,
            user=event.from_user,
            owner_id=owner_id,
            person=person,
            form=form,
        )
        return await handler(event, data)


class TargetMiddleware(BaseMiddleware):
    """Находит ученика по первому аргументу кнопки преподавателя."""

    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        request: Request = data["request"]
        args: Args = data["args"]
        async with request.sessions.begin() as session:
            target = await PersonService(session=session).by_telegram_id(args.number(0))
        if not target:
            return await request.reply_stale()
        data["target"] = target
        return await handler(event, data)
