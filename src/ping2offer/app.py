"""Запуск бота: проверка доступа, опрос Telegram, рассылка, остановка по сигналу."""

import asyncio
import contextlib
import logging
import signal
from collections.abc import Coroutine
from typing import Any

from .bot import Bot
from .db import Database
from .settings import ConfigError
from .telegram import Api, TelegramError

log = logging.getLogger(__name__)

TICK_SECONDS = 20
SYNC_RETRY_SECONDS = 120
FAILURE = (
    "Не удалось завершить действие. Проверь результат в /start. Если это карта, проверь права бота и настройки группы."
)


def report(e: Exception) -> None:
    if isinstance(e, TelegramError):
        log.error("%s", e)
    else:
        log.error("Непредвиденная ошибка", exc_info=e)


class App:
    def __init__(self, db: Database, api: Api):
        self.db = db
        self.api = api
        self.stop = asyncio.Event()
        self._sync_after = 0.0

    async def run(self) -> None:
        bot = await self._connect()
        loop = asyncio.get_running_loop()
        for s in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(s, self.stop.set)
        log.info("Готов к работе: @%s", self.db.val("username"))
        ticker = asyncio.create_task(self._tick(bot))
        try:
            while not self.stop.is_set():
                await self._poll(bot)
        finally:
            ticker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await ticker

    async def _connect(self) -> Bot:
        me = await self.api("getMe", {})
        if self.db.int_val("bot") not in (0, me["id"]):
            raise ConfigError("Эта база принадлежит другому боту. Нужен прежний бот или отдельный каталог.")
        if (await self.api("getWebhookInfo", {})).get("url"):
            raise ConfigError("Этот бот уже использует webhook. Создай отдельного бота.")
        if not me.get("can_join_groups"):
            raise ConfigError("Разреши добавление в группы через BotFather.")
        self.db.set("bot", me["id"])
        self.db.set("username", me["username"])
        return Bot(self.db, self.api, me["username"])

    async def _until_stop[T](self, work: Coroutine[Any, Any, T]) -> T | None:
        """Ждёт работу, но бросает её при остановке."""
        task = asyncio.ensure_future(work)
        stop = asyncio.ensure_future(self.stop.wait())
        try:
            await asyncio.wait({task, stop}, return_when=asyncio.FIRST_COMPLETED)
            return task.result() if task.done() else None
        finally:
            for t in (task, stop):
                t.cancel()
            await asyncio.gather(task, stop, return_exceptions=True)

    async def _tick(self, bot: Bot) -> None:
        while True:
            try:
                await bot.tick()
            except Exception as e:
                report(e)
            await asyncio.sleep(TICK_SECONDS)

    async def _poll(self, bot: Bot) -> None:
        try:
            await self._sync(bot)
            query = {
                "offset": self.db.int_val("offset"),
                "timeout": 25,
                "limit": 30,
                "allowed_updates": ["message", "callback_query"],
            }
            for update in await self._until_stop(self.api("getUpdates", query)) or []:
                if self.stop.is_set():
                    break
                await self._handle(bot, update)
                self.db.set("offset", update["update_id"] + 1)
        except Exception as e:
            report(e)
            await self._until_stop(asyncio.sleep(max(5, getattr(e, "retry_after", 0))))

    async def _sync(self, bot: Bot) -> None:
        now = asyncio.get_running_loop().time()
        if self.db.val("dirty") != "1" or now < self._sync_after:
            return
        try:
            await bot.sync()
        except TelegramError as e:
            report(e)
            self._sync_after = now + max(e.retry_after, SYNC_RETRY_SECONDS)

    async def _handle(self, bot: Bot, update: dict) -> None:
        """Ошибка в одном обновлении не должна остановить остальные."""
        try:
            await bot.handle(update)
        except Exception as e:
            report(e)
            if wait := getattr(e, "retry_after", 0):
                await self._until_stop(asyncio.sleep(wait))
            callback = update.get("callback_query") or {}
            chat = (callback.get("message") or update.get("message") or {}).get("chat") or {}
            target = chat["id"] if chat.get("type") == "private" else self.db.int_val("owner")
            if target:
                with contextlib.suppress(TelegramError):
                    await self.api("sendMessage", {"chat_id": target, "text": FAILURE})
