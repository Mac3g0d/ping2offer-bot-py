"""Маршрутизация обновлений Telegram."""

import contextlib
import secrets
from collections.abc import Callable

from .clock import now_ms
from .core import Core, Request
from .db import Database
from .student import Student
from .teacher import Teacher
from .telegram import Api, TelegramError
from .text import HOME


class Bot:
    def __init__(self, db: Database, api: Api, username: str, now: Callable[[], int] = now_ms):
        self.db = db
        self.core = Core(db, api, username, now)
        self.student = Student(self.core)
        self.teacher = Teacher(self.core)
        self.sync = self.core.sync
        self.tick = self.core.activity.tick

    async def handle(self, update: dict) -> None:
        callback = update.get("callback_query")
        message = callback.get("message") if callback else update.get("message")
        if not message or not message.get("chat"):
            return
        if target := message.get("migrate_to_chat_id"):
            return await self._migrate(message["chat"]["id"], target)
        user = (callback or message).get("from")
        if not user or user.get("is_bot"):
            return
        if callback:
            # Нажатие может устареть для Telegram, но действие ещё верно.
            with contextlib.suppress(TelegramError):
                await self.core.api("answerCallbackQuery", {"callback_query_id": callback["id"]})
        if message["chat"]["type"] != "private":
            if not callback:
                await self._group(user, message)
        elif message["chat"]["id"] == user["id"]:
            await self._private(user, message, callback)

    def _command(self, text: str) -> str:
        """Имя команды без адреса, если она обращена к этому боту."""
        name, _, address = (text.split() or [""])[0].lower().partition("@")
        ours = not address or address == self.core.username.lower()
        return name[1:] if name.startswith("/") and ours else ""

    async def _group(self, user: dict, message: dict) -> None:
        command = self._command(message.get("text") or "")
        uid, chat = user["id"], message["chat"]
        if command == "thanks" and chat["id"] == self.db.int_val("group") and not message.get("sender_chat"):
            person = self.db.person(uid)
            if person and person.step >= 0:
                if self.core.quiz.thanks(person, message):
                    text = "🤝 Спасибо учтено в номинации «Вклад в сообщество»."
                else:
                    text = (
                        f"Ответь командой /thanks@{self.core.username} на сообщение другого ученика. "
                        "Каждого можно поблагодарить один раз в месяц."
                    )
                await self.core.notify(uid, text)
        elif command == "connect" and uid == self.db.int_val("owner") and chat["type"] in ("group", "supergroup"):
            await self.teacher.offer_link(uid, message)

    async def _private(self, user: dict, message: dict, callback: dict | None) -> None:
        uid, owner = user["id"], self.db.int_val("owner")
        text = "" if callback else (message.get("text") or "").strip()
        if not owner:
            return await self._pair(uid, text)
        person = self.db.person(uid)
        if person:
            self.core.quiz.unblock(person.id)
        flow = self.core.flows.get(uid)
        if callback or text.startswith("/"):
            self.core.flows.pop(uid, None)
        if flow and flow.expires <= self.core.now():
            flow = None
        op, *args = ((callback or {}).get("data") or "").split(":")
        request = Request(user, person, flow, text, op, tuple(args))
        menu = self.teacher if uid == owner else self.student
        await (menu.on_button(request) if callback else menu.on_text(request))

    async def _pair(self, uid: int, text: str) -> None:
        """Одноразовая привязка преподавателя кодом из консоли сервера."""
        parts, code = text.split(), self.db.val("pair")
        if (
            self._command(text) == "start"
            and len(parts) > 1
            and code
            and secrets.compare_digest(parts[1].encode(), code.encode())
            and self.core.now() < self.db.int_val("until")
        ):
            with self.db.tx():
                self.db.set("owner", uid)
                self.db.set("pair", "")
                self.db.set("until", 0)
            text = "Готово. Это профиль преподавателя. Открой меню для настройки группы."
            await self.core.send(uid, text, [HOME])
        else:
            await self.core.send(uid, "Преподаватель ещё не завершил настройку бота.")

    async def _migrate(self, old: int, new: int) -> None:
        """Группа стала супергруппой: ID сменился, прежний пост редактировать нельзя."""
        if old != self.db.int_val("group"):
            return
        self.db.set("group", new)
        self.db.set("dirty", 1)
        await self.core.publish_board(new, 0)
        text = "Telegram преобразовал группу в супергруппу. Я отправил туда новую карту. Закрепи её вручную."
        await self.core.notify(self.db.int_val("owner"), text)
