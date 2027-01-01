import asyncio

import structlog

from aiogram import Bot, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramRetryAfter
from aiogram.types import ErrorEvent

from common.enum import SettingKey
from modules.course.schemas import Screen
from modules.course.services import SettingService
from modules.course.telegram import TELEGRAM_ERRORS, Sessions, notify


log = structlog.get_logger(__name__)
router = Router(name="errors")


@router.errors()
async def report_failure(event: ErrorEvent, bot: Bot, sessions: Sessions) -> None:
    """Ошибка в одном обновлении не останавливает остальные. О сбое в группе узнаёт преподаватель."""
    error = event.exception
    if isinstance(error, TELEGRAM_ERRORS):
        log.error("telegram request failed", error_type=type(error).__name__, reason=getattr(error, "message", ""))
    else:
        log.error("update handling failed", exc_info=error)
    if isinstance(error, TelegramRetryAfter):
        await asyncio.sleep(error.retry_after)
    callback = event.update.callback_query
    message = callback.message if callback else event.update.message
    if message and message.chat.type == ChatType.PRIVATE:
        chat_id = message.chat.id
    else:
        async with sessions.begin() as session:
            chat_id = await SettingService(session=session).number(SettingKey.OWNER)
    if chat_id:
        text = "Не удалось завершить действие. Проверь результат в /start. Если это карта, проверь права бота и настройки группы."
        await notify(bot=bot, chat_id=chat_id, screen=Screen(text))
