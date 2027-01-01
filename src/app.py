import asyncio

import structlog

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.strategy import FSMStrategy
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from common.clock import Clock, now_ms
from common.enum import SettingKey
from common.exceptions import ConfigError
from core.consts import (
    BOARD_RETRY_SECONDS,
    POLLING_TIMEOUT_SECONDS,
    REQUEST_TIMEOUT_SECONDS,
    SHUTDOWN_TIMEOUT_SECONDS,
    TICK_SECONDS,
)
from modules.course.board import BoardPublisher
from modules.course.delivery import DailyDelivery
from modules.course.middlewares import RequestMiddleware
from modules.course.program import course
from modules.course.services import SettingService, SetupService
from modules.course.telegram import TELEGRAM_ERRORS
from routers import router


log = structlog.get_logger(__name__)

dispatcher = Dispatcher(storage=MemoryStorage(), fsm_strategy=FSMStrategy.GLOBAL_USER)
dispatcher.message.outer_middleware(RequestMiddleware())
dispatcher.callback_query.outer_middleware(RequestMiddleware())
dispatcher.include_router(router)


def build_bot(token: str) -> Bot:
    """Обновления идут по одному, поэтому зависший запрос задерживает всех: ждём его недолго."""
    session = AiohttpSession(timeout=REQUEST_TIMEOUT_SECONDS)
    return Bot(token, session=session, default=DefaultBotProperties(link_preview_is_disabled=True))


async def prepare(*, bot: Bot, sessions: async_sessionmaker[AsyncSession], clock: Clock) -> None:
    """Бросает ConfigError, если с этим ботом или этой базой работать нельзя."""
    me = await bot.me()
    webhook = await bot.get_webhook_info()
    if webhook.url:
        msg = "Этот бот уже использует webhook. Создай отдельного бота."
        raise ConfigError(msg)
    if not me.can_join_groups:
        msg = "Разреши добавление в группы через BotFather."
        raise ConfigError(msg)
    async with sessions.begin() as session:
        settings = SettingService(session=session)
        if await settings.number(SettingKey.BOT) not in (0, me.id):
            msg = "Эта база принадлежит другому боту. Нужен прежний бот или отдельный каталог."
            raise ConfigError(msg)
        await settings.put(key=SettingKey.BOT, value=me.id)
        await settings.put(key=SettingKey.USERNAME, value=me.username)
        await SetupService(session).prepare(course=course, now=clock())


async def run_background(*, delivery: DailyDelivery, publisher: BoardPublisher) -> None:
    """Рассылка и повтор неудавшихся обновлений карты."""
    loop = asyncio.get_running_loop()
    retry_at = loop.time()
    while True:
        try:
            await delivery.run()
            if loop.time() >= retry_at:
                try:
                    await publisher.sync()
                except TELEGRAM_ERRORS as e:
                    pause = max(BOARD_RETRY_SECONDS, getattr(e, "retry_after", 0))
                    retry_at = loop.time() + pause
                    log.warning("board not updated", retry_seconds=pause)
        except TELEGRAM_ERRORS as e:
            log.warning("background telegram request failed", error_type=type(e).__name__)
        except Exception:
            log.exception("background task failed")
        await asyncio.sleep(TICK_SECONDS)


async def run(*, bot: Bot, sessions: async_sessionmaker[AsyncSession], clock: Clock = now_ms) -> None:
    """Обновления обрабатываются строго по очереди. При остановке бот дожидается конца текущего.

    Начатая отправка вопроса или карты тоже завершается: иначе после запуска она повторилась бы.
    """
    await prepare(bot=bot, sessions=sessions, clock=clock)
    publisher = BoardPublisher(bot=bot, sessions=sessions)
    delivery = DailyDelivery(bot=bot, sessions=sessions, clock=clock)
    background = asyncio.create_task(run_background(delivery=delivery, publisher=publisher))
    log.info("service started", username=(await bot.me()).username)
    try:
        await dispatcher.start_polling(
            bot,
            polling_timeout=POLLING_TIMEOUT_SECONDS,
            tasks_concurrency_limit=1,
            tasks_shutdown_timeout=SHUTDOWN_TIMEOUT_SECONDS,
            allowed_updates=["message", "callback_query"],
            close_bot_session=False,
            sessions=sessions,
            clock=clock,
            publisher=publisher,
        )
    finally:
        async with delivery.lock, publisher.lock:
            background.cancel()
        await asyncio.gather(background, return_exceptions=True)
