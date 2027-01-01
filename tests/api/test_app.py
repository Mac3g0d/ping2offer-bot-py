import asyncio
import traceback

from unittest.mock import AsyncMock

import pytest

from aiogram import Bot
from aiogram.exceptions import AiogramError, TelegramNetworkError
from aiogram.methods import GetMe, GetUpdates, GetWebhookInfo, SendMessage
from aiogram.test import BotTestEnvironment, UserActor
from aiogram.types import Message, Update

from app import dispatcher, prepare, run, run_background
from common.enum import SettingKey
from common.exceptions import ConfigError
from modules.course.board import BoardPublisher
from modules.course.delivery import DailyDelivery
from modules.course.services import SettingService
from modules.course.telegram import Sessions
from tests.consts import BOT_USERNAME, BROKEN_REPLIES, DAY, FAILURE, ILYA, NO_WEBHOOK, RATE_LIMIT, STRANGER, TEACHER, TEACHER_HOME, TOKEN
from tests.fixtures.database import FakeClock
from tests.fixtures.telegram import Sent


async def test_polling_handles_updates_in_order(bot_env: BotTestEnvironment, sessions: Sessions, clock: FakeClock) -> None:
    people = [TEACHER, STRANGER, TEACHER]
    updates = [
        Update(
            update_id=i,
            message=Message(
                message_id=i,
                date=bot_env.now,
                chat=bot_env.chat(uid).as_chat(),
                from_user=bot_env.user(uid).user.as_user(),
                text="/start",
            ),
        )
        for i, uid in enumerate(people, 10)
    ]
    bot_env.on(GetWebhookInfo).returns(NO_WEBHOOK)
    bot_env.on(GetUpdates).returns(updates, times=1).raises(TelegramNetworkError, "timeout")
    polling = asyncio.create_task(run(bot=bot_env.bot, sessions=sessions, clock=clock))

    await bot_env.wait_for(lambda: bot_env.calls.count(SendMessage) >= len(people))

    await dispatcher.stop_polling()
    await polling
    assert [call.chat_id for call in bot_env.calls.all(SendMessage)] == people, "обновления обработаны не по порядку"


async def test_failure_is_reported_to_user(bot_env: BotTestEnvironment, teacher: UserActor, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("modules.course.request.show", AsyncMock(side_effect=RuntimeError("сбой")))

    await teacher.send("/start")

    bot_env.assert_unhandled()
    assert FAILURE in teacher.chat.messages[-1].text, "пользователь не узнал о сбое"


async def test_bot_works_after_rate_limit(bot_env: BotTestEnvironment, teacher: UserActor, monkeypatch: pytest.MonkeyPatch) -> None:
    sleep = AsyncMock()
    monkeypatch.setattr("modules.course.routers.errors.asyncio.sleep", sleep)
    with bot_env.on(SendMessage).raises(RATE_LIMIT):
        await teacher.send("/start")
    bot_env.assert_unhandled()

    await teacher.send("/start")

    sleep.assert_awaited_once_with(RATE_LIMIT.retry_after)
    assert TEACHER_HOME in teacher.chat.messages[-1].text, "бот перестал отвечать"


async def test_start_saves_username(bot_env: BotTestEnvironment, sessions: Sessions, clock: FakeClock) -> None:
    bot_env.on(GetWebhookInfo).returns(NO_WEBHOOK)

    await prepare(bot=bot_env.bot, sessions=sessions, clock=clock)

    async with sessions.begin() as session:
        assert await SettingService(session=session).text(SettingKey.USERNAME) == BOT_USERNAME, "имя бота не сохранено"


async def test_start_with_webhook_is_refused(bot_env: BotTestEnvironment, sessions: Sessions, clock: FakeClock) -> None:
    bot_env.on(GetWebhookInfo).returns(NO_WEBHOOK.model_copy(update={"url": "https://example.com"}))

    with pytest.raises(ConfigError, match="webhook"):
        await prepare(bot=bot_env.bot, sessions=sessions, clock=clock)


async def test_start_without_group_access_is_refused(
    bot_env: BotTestEnvironment,
    sessions: Sessions,
    clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bot_env.on(GetWebhookInfo).returns(NO_WEBHOOK)
    me = (await bot_env.bot.me()).model_copy(update={"can_join_groups": False})
    monkeypatch.setattr(bot_env.bot, "me", AsyncMock(return_value=me))

    with pytest.raises(ConfigError, match="добавление в группы"):
        await prepare(bot=bot_env.bot, sessions=sessions, clock=clock)


async def test_start_with_foreign_database_is_refused(bot_env: BotTestEnvironment, sessions: Sessions, clock: FakeClock) -> None:
    bot_env.on(GetWebhookInfo).returns(NO_WEBHOOK)
    async with sessions.begin() as session:
        await SettingService(session=session).put(key=SettingKey.BOT, value=1)

    with pytest.raises(ConfigError, match="другому боту"):
        await prepare(bot=bot_env.bot, sessions=sessions, clock=clock)


@pytest.mark.parametrize("reply", BROKEN_REPLIES.values(), ids=BROKEN_REPLIES)
async def test_token_is_not_in_traceback(broken_bot: Bot) -> None:
    with pytest.raises(AiogramError) as error:
        await broken_bot.get_me()

    report = "".join(traceback.format_exception(error.value))
    assert TOKEN not in report, "токен попал в текст ошибки"


@pytest.mark.usefixtures("ilya")
async def test_background_survives_failures(
    sent: Sent,
    publisher: BoardPublisher,
    clock: FakeClock,
    delivery: DailyDelivery,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    errors = [RuntimeError("сбой"), TelegramNetworkError(method=GetMe(), message="timeout")]
    done = asyncio.Event()
    original = delivery.run

    async def fail_twice() -> None:
        if errors:
            raise errors.pop()
        await original()
        done.set()

    monkeypatch.setattr(delivery, "run", fail_twice)
    monkeypatch.setattr("app.TICK_SECONDS", 0)
    clock.time += DAY

    background = asyncio.create_task(run_background(delivery=delivery, publisher=publisher))

    async with asyncio.timeout(5):
        await done.wait()
    background.cancel()
    await asyncio.gather(background, return_exceptions=True)
    assert len(sent(ILYA)) == 1, "рассылка не восстановилась"
