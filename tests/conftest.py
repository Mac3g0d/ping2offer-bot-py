import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest

from ping2offer.bot import Bot
from ping2offer.course import Course
from ping2offer.db import Database
from ping2offer.telegram import TelegramError

ROOT = Path(__file__).parent.parent
TEACHER = 901
ILYA, TIMUR, NEWCOMER = 1, 2, 3
GROUP = -100
HOUR, DAY = 3_600_000, 86_400_000


def ms(iso: str) -> int:
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


MONDAY = ms("2027-01-04T07:00:00Z")  # 10:00 в Москве


class Chat:
    """Поддельный Telegram с управляемым временем: записывает вызовы и нажимает кнопки."""

    def __init__(self, db: Database):
        self.db = db
        self.time = MONDAY
        self.calls: list[dict] = []
        self.users: dict[int, dict] = {}
        self.fail: Callable[[str, dict], TelegramError | None] = lambda method, payload: None
        self.restart()

    def restart(self) -> None:
        self.bot = Bot(self.db, self.api, "CourseBot", lambda: self.time)
        self.bot.core.activity.sleep = self._no_sleep
        self.quiz = self.bot.core.quiz

    @staticmethod
    async def _no_sleep(_: float) -> None: ...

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

    def _user(self, uid: int) -> dict:
        return {"id": uid, "first_name": "Илья", **self.users.get(uid, {})}

    async def say(self, uid: int, text: str, chat: int | None = None, **extra) -> None:
        where = {"id": uid, "type": "private"} if chat is None else {"id": chat, "type": "supergroup", "title": "Сети"}
        message = {"chat": where, "from": self._user(uid), "message_id": 73, "text": text, **extra}
        await self.bot.handle({"message": message})

    async def tap(self, uid: int, data: str) -> None:
        message = {"message_id": 59, "chat": {"type": "private", "id": uid}}
        await self.bot.handle(
            {"callback_query": {"id": "cb", "data": data, "from": self._user(uid), "message": message}}
        )

    async def click(self, uid: int, *labels: str) -> None:
        for label in labels:
            await self.tap(uid, self.button(label))

    def answer(self, uid: int, row, right: bool = True):
        key = json.loads(row["body"])["key"]
        return self.quiz.check(uid, row["token"], key if right else (key + 1) % 3)

    def total(self, uid: int) -> int:
        return self.quiz.points(uid, self.quiz.local(uid)).total

    def monthly(self, uid: int) -> int:
        return self.quiz.points(uid, self.quiz.local(uid)).monthly


@pytest.fixture(scope="session")
def course() -> Course:
    return Course.load(ROOT / "course.json")


@pytest.fixture
def empty_db(course):
    db = Database(":memory:", course)
    yield db
    db.close()


@pytest.fixture
def db(empty_db):
    """Преподаватель, группа, ученики на 1.1 и 3.3, одна заявка."""
    empty_db.set("owner", TEACHER)
    empty_db.set("group", GROUP)
    empty_db.set("post", 18)
    empty_db.run("INSERT INTO people(id,alias,step) VALUES(1,'Илья',0),(2,'Тимур',6),(3,'Тест',-1)")
    return empty_db


@pytest.fixture
def chat(db) -> Chat:
    return Chat(db)


@pytest.fixture
def fresh(empty_db) -> Chat:
    """Бот сразу после установки."""
    return Chat(empty_db)
