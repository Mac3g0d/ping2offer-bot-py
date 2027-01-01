import asyncio

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import pytest

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.session.middlewares.base import NextRequestMiddlewareType
from aiogram.client.telegram import TelegramAPIServer
from aiogram.methods import EditMessageText, SendMessage, TelegramMethod
from aiogram.test import Blueprint, BotTestEnvironment, UserActor
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from app import dispatcher
from common.enum import SettingKey
from common.text import tg_len
from modules.course.board import BoardPublisher
from modules.course.delivery import DailyDelivery
from modules.course.services import SettingService
from modules.course.telegram import Sessions
from tests.consts import (
    BOARD_POST,
    BOT_USERNAME,
    CALLBACK_LIMIT,
    GROUP,
    ILYA,
    MESSAGE_LIMIT,
    NEWCOMER,
    OTHER_GROUP,
    SLOW_REPLY_SECONDS,
    STRANGER,
    SUPERGROUP,
    TEACHER,
    TIMUR,
    TOKEN,
)
from tests.fixtures.database import FakeClock


type Press = Callable[[int, str], Awaitable[None]]
type Click = Callable[..., Awaitable[str]]
type Sent = Callable[[int], list[str]]


async def check_limits(make_request: NextRequestMiddlewareType[Any], bot: Bot, method: TelegramMethod[Any]) -> Any:
    """Ограничения Bot API, которые aiogram.test не проверяет."""
    if isinstance(method, SendMessage | EditMessageText):
        assert 0 < tg_len(method.text or "") <= MESSAGE_LIMIT, "Telegram не примет текст такой длины"
        markup = method.reply_markup
        for row in markup.inline_keyboard if isinstance(markup, InlineKeyboardMarkup) else []:
            assert row, "пустой ряд кнопок"
            for button in row:
                assert button.text.strip(), "кнопка без текста"
                size = len((button.callback_data or button.url or "").encode())
                assert 0 < size <= CALLBACK_LIMIT, f"callback_data {button.callback_data}"
    return await make_request(bot, method)


@pytest.fixture(scope="session")
def bot_blueprint() -> Blueprint:
    blueprint = Blueprint(token=TOKEN, bot_username=BOT_USERNAME)
    users = [blueprint.add_user("Илья", id=uid) for uid in (TEACHER, ILYA, TIMUR, NEWCOMER, STRANGER, STRANGER + 1)]
    for user in users:
        blueprint.add_private_chat(user)
    members = dict.fromkeys(users, "member")
    group = blueprint.add_supergroup("Сети", id=GROUP, members=members)
    blueprint.add_topic(group, "Карта")
    for chat_id in (SUPERGROUP, OTHER_GROUP):
        blueprint.add_supergroup("Сети", id=chat_id, members=members)
    return blueprint


@pytest.fixture
def bot_dispatcher(monkeypatch: pytest.MonkeyPatch) -> Dispatcher:
    """Диспетчер общий, а цикл событий у каждого теста свой: сигналы остановки от прежнего цикла не подходят."""
    monkeypatch.setattr(dispatcher, "_stop_signal", None)
    monkeypatch.setattr(dispatcher, "_stopped_signal", None)
    return dispatcher


@pytest.fixture
def bot_env_assert_updates_handled() -> bool:
    """Тест падает, если обработчик завершился ошибкой. Ожидаемый сбой отмечает bot_env.assert_unhandled()."""
    return True


@pytest.fixture
async def bot_env(bot_env: BotTestEnvironment, sessions: Sessions, clock: FakeClock) -> BotTestEnvironment:
    """Бот с преподавателем и группой, в которой уже есть карта."""
    bot_env.session.middleware(check_limits)
    bot_env.dispatcher.workflow_data.update(
        sessions=sessions,
        clock=clock,
        publisher=BoardPublisher(bot=bot_env.bot, sessions=sessions),
    )
    group = bot_env.chat(GROUP)
    group.last_message_id = BOARD_POST
    group.add_message(
        Message(
            message_id=BOARD_POST,
            date=bot_env.now,
            chat=group.as_chat(),
            from_user=bot_env.world.bot_user.as_user(),
            text="Карта",
        ),
    )
    return bot_env


@pytest.fixture
def publisher(bot_env: BotTestEnvironment) -> BoardPublisher:
    return bot_env.dispatcher.workflow_data["publisher"]


@pytest.fixture
def teacher(bot_env: BotTestEnvironment) -> UserActor:
    return bot_env.user(TEACHER)


@pytest.fixture
def student(bot_env: BotTestEnvironment) -> UserActor:
    return bot_env.user(ILYA)


@pytest.fixture
def press(bot_env: BotTestEnvironment) -> Press:
    """Нажимает кнопку с любыми данными, как из давнего сообщения: она могла устареть или быть подделана."""

    async def execute(uid: int, data: str) -> None:
        actor = bot_env.user(uid)
        message = actor.chat.add_message(
            Message(
                message_id=actor.chat.allocate_message_id(),
                date=bot_env.now,
                chat=actor.chat.as_chat(),
                from_user=bot_env.world.bot_user.as_user(),
                text="Давнее сообщение",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Кнопка", callback_data=data)]]),
            ),
        )
        await actor.click(data, message=message)

    return execute


@pytest.fixture
def click(bot_env: BotTestEnvironment) -> Click:
    """Нажимает кнопки по тексту, каждую — в последнем сообщении чата. Возвращает данные последней для повторного нажатия."""

    async def execute(uid: int, *labels: str) -> str:
        actor, data = bot_env.user(uid), ""
        for label in labels:
            message = actor.chat.messages[-1]
            buttons = [button for row in message.reply_markup.inline_keyboard for button in row] if message.reply_markup else []
            found = [button for button in buttons if label in button.text]
            assert found, f"нет кнопки «{label}» среди {[button.text for button in buttons]}"
            data = found[0].callback_data or ""
            await actor.click(data, message=message)
        return data

    return execute


@pytest.fixture
def sent(bot_env: BotTestEnvironment) -> Sent:
    """Тексты новых сообщений бота в чат, включая недоставленные."""

    def texts(chat_id: int) -> list[str]:
        return [call.text for call in bot_env.calls.all(SendMessage) if call.chat_id == chat_id]

    return texts


@pytest.fixture
async def broken_bot(reply: bytes) -> AsyncIterator[Bot]:
    """Настоящий HTTP-клиент aiogram и сервер, который отвечает неправильно.

    Закрывается сам клиент aiohttp: AiohttpSession.close() после этого ждёт ещё 250 мс ради SSL, которого здесь нет.
    """

    async def answer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.readuntil(b"\r\n\r\n")
        writer.write(reply)
        await writer.drain()
        writer.close()

    async with await asyncio.start_server(answer, "127.0.0.1", 0) as listener:
        port = listener.sockets[0].getsockname()[1]
        session = AiohttpSession(api=TelegramAPIServer.from_base(f"http://127.0.0.1:{port}"))
        yield Bot(TOKEN, session=session)
        await (await session.create_session()).close()


@pytest.fixture
def delivery(bot_env: BotTestEnvironment, sessions: Sessions, clock: FakeClock) -> DailyDelivery:
    async def no_sleep(_: float) -> None: ...

    return DailyDelivery(bot=bot_env.bot, sessions=sessions, clock=clock, sleep=no_sleep)


@pytest.fixture
def slow_reply(bot_env: BotTestEnvironment) -> asyncio.Event:
    """Telegram принимает сообщение сразу, а отвечает с задержкой. Событие срабатывает, когда первое сообщение принято."""
    accepted = asyncio.Event()

    async def delay(make_request: NextRequestMiddlewareType[Any], bot: Bot, method: TelegramMethod[Any]) -> Any:
        response = await make_request(bot, method)
        if isinstance(method, SendMessage):
            accepted.set()
            await asyncio.sleep(SLOW_REPLY_SECONDS)
        return response

    bot_env.session.middleware(delay)
    return accepted


@pytest.fixture
async def publication(publisher: BoardPublisher, sessions: Sessions, slow_reply: asyncio.Event) -> asyncio.Task[None]:
    """Первая публикация карты: Telegram её уже принял, но бот ещё не записал номер поста."""
    async with sessions.begin() as session:
        settings = SettingService(session=session)
        await settings.put(key=SettingKey.POST, value="")
        await settings.mark_board_dirty()
    task = asyncio.create_task(publisher.sync())
    await slow_reply.wait()
    return task
