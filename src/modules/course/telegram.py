from typing import Final

from aiogram import Bot
from aiogram.exceptions import ClientDecodeError, TelegramAPIError
from aiogram.types import InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from modules.course.schemas import Screen


type Sessions = async_sessionmaker[AsyncSession]

TELEGRAM_ERRORS: Final = (TelegramAPIError, ClientDecodeError)


async def show(*, bot: Bot, chat_id: int, screen: Screen) -> None:
    await bot.send_message(chat_id, screen.text, reply_markup=InlineKeyboardMarkup(inline_keyboard=screen.keyboard))


async def notify(*, bot: Bot, chat_id: int, screen: Screen) -> bool:
    """False, если сообщение не доставлено. Уже сохранённое действие это не отменяет."""
    try:
        await show(bot=bot, chat_id=chat_id, screen=screen)
    except TELEGRAM_ERRORS:
        return False
    return True
