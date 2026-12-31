"""Общее для меню ученика и преподавателя: отправка, формы, карта группы, коллекция медалей."""

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from sqlite3 import Row
from typing import Any
from uuid import uuid4

from .activity import Activity
from .clock import now_ms
from .db import Database
from .quiz import Quiz
from .telegram import Api, TelegramError
from .text import AWARDS_BUTTON, HOME, Keyboard, arrows, btn, chunks, clamp_page, paged, to_int

NAMES_PAGE = 30
FORM_TTL = 600


@dataclass(frozen=True)
class Flow:
    """Незаконченная форма или подтверждение. Хранится в памяти до expires."""

    kind: str
    expires: int
    data: dict[str, Any] = field(default_factory=dict)

    def __getitem__(self, key: str) -> Any:
        return self.data[key]


@dataclass(frozen=True)
class Request:
    """Действие в личном чате: кнопка (op и args) или текст."""

    user: dict
    person: Row | None
    flow: Flow | None
    text: str = ""
    op: str = ""
    args: tuple[str, ...] = ()

    @property
    def uid(self) -> int:
        return self.user["id"]

    def arg(self, i: int) -> str:
        return self.args[i] if i < len(self.args) else ""

    def int(self, i: int) -> int | None:
        return to_int(self.arg(i))

    def confirmed(self, kind: str, nonce: str, **expected: Any) -> bool:
        """Подтверждение относится именно к последней показанной форме."""
        f = self.flow
        return (
            f is not None
            and f.kind == kind
            and secrets.compare_digest(f["nonce"].encode(), nonce.encode())
            and all(f[k] == v for k, v in expected.items())
        )


class Core:
    def __init__(self, db: Database, api: Api, username: str, now: Callable[[], int] = now_ms):
        self.db = db
        self.course = db.course
        self.api = api
        self.username = username
        self.now = now
        self.flows: dict[int, Flow] = {}
        self.quiz = Quiz(db, now)
        self.activity = Activity(self.quiz, self.send, username)
        self.group_keys = [[{"text": "Мой профиль и награды", "url": f"https://t.me/{username}?start=profile"}]]

    # Отправка

    async def send(self, chat_id: int, text: str, keys: Keyboard | None = None) -> Any:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "link_preview_options": {"is_disabled": True},
        }
        if keys:
            payload["reply_markup"] = {"inline_keyboard": keys}
        return await self.api("sendMessage", payload)

    async def notify(self, uid: int, text: str, keys: Keyboard | None = None) -> bool:
        """Уведомление, недоставка которого не отменяет действие."""
        try:
            await self.send(uid, text, keys or [HOME])
        except TelegramError:
            return False
        return True

    async def stale(self, uid: int) -> None:
        await self.send(uid, "Данные изменились или действие устарело. Открой меню заново.", [HOME])

    # Карта группы

    async def publish_board(self, chat: int, thread: int) -> None:
        payload = {
            "chat_id": chat,
            "text": self.db.board(),
            "reply_markup": {"inline_keyboard": self.group_keys},
        }
        if thread:
            payload["message_thread_id"] = thread
        post = await self.api("sendMessage", payload)
        with self.db.tx():
            self.db.set("group", chat)
            self.db.set("post", post["message_id"])
            self.db.set("thread", thread)
            self.db.set("dirty", 0)

    async def sync(self) -> None:
        """Обновляет закреплённую карту, если прогресс изменился."""
        if not self.db.val("group") or self.db.val("dirty") != "1":
            return
        try:
            await self.api(
                "editMessageText",
                {
                    "chat_id": self.db.int_val("group"),
                    "message_id": self.db.int_val("post"),
                    "text": self.db.board(),
                    "reply_markup": {"inline_keyboard": self.group_keys},
                },
            )
        except TelegramError as e:
            if not e.unchanged:
                raise
        self.db.set("dirty", 0)

    async def try_sync(self) -> bool:
        """Данные уже сохранены: если карта недоступна, цикл опроса повторит попытку."""
        try:
            await self.sync()
        except TelegramError:
            return False
        return True

    # Формы

    def start_flow(self, uid: int, kind: str, ttl: int = FORM_TTL, **data: Any) -> str:
        nonce = str(uuid4())
        self.flows[uid] = Flow(kind, self.now() + ttl * 1000, {**data, "nonce": nonce})
        return nonce

    # Общие экраны

    async def show_map(self, uid: int) -> None:
        buttons = []
        for step in range(self.course.employed + 1):
            short = {self.course.interviews: "Собеседования", self.course.employed: "Работа"}.get(step)
            buttons.append(btn(short or self.course.stages[step].code, f"peers:{step}:0"))
        await self.send(uid, self.db.board(), [*chunks(buttons, 4), HOME])

    async def show_peers(self, uid: int, step: int | None, page: int | None) -> None:
        if step is None or not 0 <= step <= self.course.employed:
            return await self.stale(uid)
        pages = chunks(self.db.group_names(step), NAMES_PAGE)
        current = clamp_page(page, len(pages))
        separator = "\n" if step == self.course.employed else ", "
        names = separator.join(pages[current]) if pages else "Пока никого."
        text = f"{self.course.label(step)}\n{self.course.rank_line(step)}\n\n{names}"
        keys = [*arrows(current, len(pages), f"peers:{step}:"), [btn("Карта группы", "map")], HOME]
        await self.send(uid, text, keys)

    def _collection(self, owner: int) -> list[Row]:
        return self.db.all(
            "SELECT m.*, e.at FROM medals m LEFT JOIN earned e ON m.id=e.medal AND e.person=? ORDER BY m.id",
            owner,
        )

    async def show_shelf(self, uid: int, owner: int, title: str, page: int | None, teacher: bool) -> None:
        """Список медалей. owner=0 — общий каталог."""
        medals = self._collection(owner)
        rows = []
        for m in medals:
            mark = "" if not owner else "✅ " if m["at"] else "🔒 "
            rows.append([btn(f"{mark}{m['topic']} · {m['title']}", f"item:{owner}:{m['id']}")])
        text = [title]
        if owner:
            text.append(f"Собрано {sum(bool(m['at']) for m in medals)} из {len(medals)}")
            text += [b["title"] for b in self.db.all("SELECT title FROM badges WHERE person=?", owner)]
        keys = paged(rows, page, f"shelf:{owner}:")
        if not teacher:
            keys.insert(-1, [AWARDS_BUTTON])
        await self.send(uid, "\n".join(text), keys)

    async def show_medal(self, uid: int, owner: int, mid: int | None, extra: Callable[[Row], Keyboard]) -> None:
        medal = next((m for m in self._collection(owner) if m["id"] == mid), None)
        if not medal:
            return await self.stale(uid)
        text = f"{medal['topic']} · {medal['title']}\n\n{medal['task']}"
        if medal["at"]:
            text += f"\n\n✅ Получена {datetime.fromtimestamp(medal['at'], UTC):%Y-%m-%d}"
        await self.send(uid, text, [*extra(medal), [btn("К коллекции", f"shelf:{owner}:0")], HOME])


def visibility_button(job: Row) -> list[dict[str, str]]:
    text = "Скрыть должность" if job["visible"] else "Показать должность на карте"
    return [btn(text, "visibility:" + job["token"])]
