from collections.abc import Callable

import pytest

from ping2offer.bot import Bot
from ping2offer.db import Database
from ping2offer.telegram import TelegramError
from tests.constants import TEACHER
from tests.factories import CallbackFactory, MessageFactory, UpdateFactory, UserFactory
from tests.fixtures.database import Clock


async def no_sleep(_: float) -> None: ...


class Chat:
    """Поддельный Telegram: записывает вызовы API, отправляет сообщения и нажимает кнопки."""

    def __init__(self, db: Database, clock: Clock):
        self.db = db
        self.clock = clock
        self.calls: list[dict] = []
        self.users: dict[int, dict] = {}
        self.fail: Callable[[str, dict], TelegramError | None] = lambda method, payload: None
        self.restart()

    def restart(self) -> None:
        self.bot = Bot(self.db, self.api, "CourseBot", self.clock)
        self.bot.core.activity.sleep = no_sleep

    async def api(self, method: str, payload: dict) -> dict:
        # Ограничения Bot API проверяются в каждом тесте.
        assert len(payload.get("text", "").encode("utf-16-le")) // 2 <= 4096
        for row in payload.get("reply_markup", {}).get("inline_keyboard", []):
            for button in row:
                assert len(button.get("callback_data", "").encode()) <= 64
        self.calls.append({"method": method, **payload})
        if error := self.fail(method, payload):
            raise error
        return {"message_id": len(self.calls)}

    @property
    def text(self) -> str:
        return self.calls[-1]["text"]

    def sent(self, uid: int) -> list[str]:
        return [c["text"] for c in self.calls if c["method"] == "sendMessage" and c["chat_id"] == uid]

    def buttons(self) -> list[dict]:
        keyboard = self.calls[-1].get("reply_markup", {}).get("inline_keyboard", [])
        return [button for row in keyboard for button in row]

    def button(self, label: str) -> str:
        found = [b["callback_data"] for b in self.buttons() if label in b["text"]]
        assert found, f"Нет кнопки «{label}» среди {[b['text'] for b in self.buttons()]}"
        return found[0]

    async def say(self, uid: int, text: str, chat: int | None = None, **extra) -> None:
        extra["from"] = UserFactory.build(id=uid, **self.users.get(uid, {}))
        if chat is None:
            message = MessageFactory.private(uid, text, **extra)
        else:
            message = MessageFactory.group(uid, chat, text, **extra)
        await self.bot.handle(UpdateFactory.build(message=message))

    async def tap(self, uid: int, data: str) -> None:
        callback = CallbackFactory.press(uid, data, **self.users.get(uid, {}))
        await self.bot.handle(UpdateFactory.build(callback_query=callback))

    async def click(self, uid: int, *labels: str) -> None:
        for label in labels:
            await self.tap(uid, self.button(label))


@pytest.fixture
def chat(db: Database, clock: Clock) -> Chat:
    """Бот с группой и учениками."""
    return Chat(db, clock)


@pytest.fixture
def fresh(empty_db: Database, clock: Clock) -> Chat:
    """Бот сразу после установки."""
    return Chat(empty_db, clock)


@pytest.fixture
def paired(fresh: Chat) -> Chat:
    """Преподаватель привязан, группы и учеников ещё нет."""
    fresh.db.set("owner", TEACHER)
    return fresh


@pytest.fixture
async def graduate(chat: Chat, alumnus) -> Chat:
    """Преподаватель указал трудоустроенному Илье должность."""
    await chat.tap(TEACHER, f"job:{alumnus.telegram_id}")
    await chat.say(TEACHER, "Network Engineer")
    await chat.click(TEACHER, "Сохранить должность")
    return chat
