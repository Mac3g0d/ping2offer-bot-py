import asyncio

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from common.enum import SettingKey
from modules.course.services import BoardService, SettingService
from modules.course.telegram import TELEGRAM_ERRORS, Sessions


class BoardPublisher:
    """Карта в группе: один пост, который бот редактирует.

    Публикации идут по очереди: карту обновляют и обработчики, и фоновая задача.
    Под lock меняют и саму группу: иначе публикация, начатая раньше, записала бы прежнюю.
    """

    def __init__(self, *, bot: Bot, sessions: Sessions) -> None:
        self.bot = bot
        self.sessions = sessions
        self.lock = asyncio.Lock()

    async def publish(self, *, chat_id: int, thread_id: int) -> None:
        """Отправляет новый пост и запоминает группу."""
        async with self.lock:
            await self._publish(chat_id=chat_id, thread_id=thread_id)

    async def sync(self) -> None:
        """Обновляет пост, если прогресс изменился. Если поста в группе ещё нет, отправляет его."""
        async with self.lock:
            async with self.sessions.begin() as session:
                settings = SettingService(session=session)
                group, post = await settings.number(SettingKey.GROUP), await settings.number(SettingKey.POST)
                thread = await settings.number(SettingKey.THREAD)
                mark = await settings.text(SettingKey.DIRTY)
                text = await BoardService(session).text()
            if not group or not mark:
                return
            if not post:
                await self._publish(chat_id=group, thread_id=thread)
                return
            try:
                await self.bot.edit_message_text(text=text, chat_id=group, message_id=post, reply_markup=await self._keyboard())
            except TelegramBadRequest as e:
                if "message is not modified" not in e.message:
                    raise
            async with self.sessions.begin() as session:
                await self._clear(settings=SettingService(session=session), mark=mark)

    async def try_sync(self) -> bool:
        """False, если карта недоступна. Данные уже сохранены, фоновая задача повторит попытку."""
        try:
            await self.sync()
        except TELEGRAM_ERRORS:
            return False
        return True

    async def _publish(self, *, chat_id: int, thread_id: int) -> None:
        async with self.sessions.begin() as session:
            mark = await SettingService(session=session).text(SettingKey.DIRTY)
            text = await BoardService(session).text()
        message = await self.bot.send_message(
            chat_id,
            text,
            message_thread_id=thread_id or None,
            reply_markup=await self._keyboard(),
        )
        async with self.sessions.begin() as session:
            settings = SettingService(session=session)
            await settings.put(key=SettingKey.GROUP, value=chat_id)
            await settings.put(key=SettingKey.POST, value=message.message_id)
            await settings.put(key=SettingKey.THREAD, value=thread_id)
            await self._clear(settings=settings, mark=mark)

    @staticmethod
    async def _clear(*, settings: SettingService, mark: str) -> None:
        """Если за время отправки прогресс снова изменился, метка другая и карта обновится ещё раз."""
        if await settings.text(SettingKey.DIRTY) == mark:
            await settings.put(key=SettingKey.DIRTY, value="")

    async def _keyboard(self) -> InlineKeyboardMarkup:
        url = f"https://t.me/{(await self.bot.me()).username}?start=profile"
        return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Мой профиль и награды", url=url)]])
