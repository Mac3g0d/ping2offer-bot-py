"""Общее для меню ученика и преподавателя: отправка, формы, карта группы, коллекция медалей."""

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from .activity import Activity, Viewer
from .clock import now_ms
from .db import Database
from .models import EarnedMedal, Job, Medal, Person
from .quiz import Quiz
from .telegram import Api, TelegramError
from .text import AWARDS_BUTTON, HOME, Keyboard, arrows, btn, chunks, clamp_page, paged, to_int, to_uuid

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
    person: Person | None
    flow: Flow | None
    text: str = ""
    op: str = ""
    args: tuple[str, ...] = ()

    @property
    def uid(self) -> int:
        return self.user["id"]

    @property
    def viewer(self) -> Viewer:
        return Viewer(self.uid, self.person.id if self.person else None)

    def arg(self, i: int) -> str:
        return self.args[i] if i < len(self.args) else ""

    def int(self, i: int) -> int | None:
        return to_int(self.arg(i))

    def uuid(self, i: int) -> UUID | None:
        return to_uuid(self.arg(i))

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

    async def show_shelf(self, r: Request, owner: Person | None, title: str, teacher: bool) -> None:
        """Список медалей. Без owner — общий каталог."""
        medals = self.db.collection(owner.id if owner else None)
        chat = owner.telegram_id if owner else 0
        rows = []
        for medal, earned in medals:
            mark = "" if not owner else "✅ " if earned else "🔒 "
            rows.append([btn(f"{mark}{medal.topic} · {medal.title}", f"item:{chat}:{medal.id}")])
        text = [title]
        if owner:
            text.append(f"Собрано {sum(earned is not None for _, earned in medals)} из {len(medals)}")
            text += self.db.badges(owner.id)
        keys = paged(rows, r.int(1), f"shelf:{chat}:")
        if not teacher:
            keys.insert(-1, [AWARDS_BUTTON])
        await self.send(r.uid, "\n".join(text), keys)

    async def show_medal(
        self, r: Request, owner: Person | None, extra: Callable[[Medal, EarnedMedal | None], Keyboard]
    ) -> None:
        medal = self.db.medal(r.uuid(1))
        if not medal:
            return await self.stale(r.uid)
        earned = self.db.earned(owner.id, medal.id) if owner else None
        text = f"{medal.topic} · {medal.title}\n\n{medal.task}"
        if earned:
            text += f"\n\n✅ Получена {earned.created_at:%Y-%m-%d}"
        chat = owner.telegram_id if owner else 0
        keys = [*extra(medal, earned), [btn("К коллекции", f"shelf:{chat}:0")], HOME]
        await self.send(r.uid, text, keys)


def visibility_button(job: Job) -> list[dict[str, str]]:
    text = "Скрыть должность" if job.visible else "Показать должность на карте"
    return [btn(text, "visibility:" + job.token)]
