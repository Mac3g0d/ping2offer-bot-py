"""Меню ученика: заявка, профиль, путь, должность, медали."""

from uuid import uuid4

from .core import Core, Request, visibility_button
from .text import AWARDS_BUTTON, HOME, btn, telegram_alias


class Student:
    def __init__(self, core: Core):
        self.core = core
        self.db = core.db
        self.course = core.course
        self._routes = {
            "path": self.path,
            "visibility": self.visibility,
            "map": lambda r: core.show_map(r.uid),
            "peers": lambda r: core.show_peers(r.uid, r.int(0), r.int(1)),
            "shelf": self.shelf,
            "item": self.item,
            "share": self.share,
            "post": self.post,
        }

    async def on_text(self, r: Request) -> None:
        cmd, *args = r.text.split() or [""]
        zone_command = cmd.lower() in ("/tz", f"/tz@{self.core.username.lower()}")
        if zone_command and r.person and r.person["step"] >= 0:
            await self.core.activity.change_zone(r.uid, args[0] if args else None)
        else:
            await self.home(r)

    async def on_button(self, r: Request) -> None:
        p = r.person
        if r.op == "rename" and p:
            await self.identity_preview(r)
        elif r.op == "identity":
            await self.save_identity(r)
        elif r.op == "withdraw" and p and p["step"] < 0:
            self.db.run("DELETE FROM people WHERE id=? AND step=-1", r.uid)
            await self.core.send(r.uid, "Заявка отозвана.", [HOME])
        elif not p or p["step"] < 0:
            await self.home(r)
        elif route := self._routes.get(r.op):
            await route(r)
        elif not await self.core.activity.handle(r.uid, False, ":".join((r.op, *r.args))):
            await self.home(r)

    def _alias(self, r: Request) -> str:
        others = self.db.all("SELECT alias FROM people WHERE id<>?", r.uid)
        return telegram_alias(r.user, (o["alias"] for o in others))

    # Заявка и подпись

    async def identity_preview(self, r: Request) -> None:
        """Показывает, что увидит группа, до сохранения."""
        p, alias = r.person, self._alias(r)
        nonce = self.core.start_flow(r.uid, "identity", alias=alias, previous=p["alias"] if p else None)
        intro = "Обновить подпись на карте?" if p else "Привет! 👋 Это Ping2Offer."
        visibility = (
            f"👤 Подпись на карте — {alias}\nГруппа увидит эту подпись и твой текущий этап, включая трудоустройство."
        )
        note = (
            "Твой прогресс и медали сохранятся."
            if p
            else "Бот сохранит твой Telegram ID, подпись и прогресс. После одобрения группа увидит этап и "
            "набранные XP. Вопрос дня приходит в личку в 10:00. В профиле можно выбрать часовой пояс "
            "или отключить рассылку."
        )
        keys = [[btn("Обновить подпись" if p else "Подать заявку", f"identity:{nonce}")]]
        if p:
            keys.append(HOME)
        await self.core.send(r.uid, "\n\n".join([intro, visibility, note]), keys)

    async def save_identity(self, r: Request) -> None:
        p, say = r.person, self.core.send
        if not r.confirmed("identity", r.arg(0), previous=p["alias"] if p else None):
            return await self.home(r)
        alias = self._alias(r)
        if alias != r.flow["alias"]:  # ник сменили или имя заняли после показа
            return await self.identity_preview(r)
        if not p:
            self.db.run("INSERT INTO people(id,alias) VALUES(?,?)", r.uid, alias)
            await self.core.notify(
                self.db.int_val("owner"),
                f"Новая заявка: {alias}\nTelegram ID: {r.uid}",
                [[btn("Проверить заявку", f"person:{r.uid}")], HOME],
            )
            await say(r.uid, "Заявка отправлена. После подтверждения здесь появится профиль.", [HOME])
            return
        if alias == p["alias"]:
            return await self.home(r)
        with self.db.tx():
            self.db.run("UPDATE people SET alias=?, revision=revision+1 WHERE id=?", alias, r.uid)
            if p["step"] >= 0:
                self.db.set("dirty", 1)
        if p["step"] >= 0 and not await self.core.try_sync():
            await say(r.uid, "Подпись сохранена. Бот повторит обновление карты позже.", [HOME])
            return
        await say(r.uid, f"Подпись обновлена — {alias}.", [HOME])

    # Профиль

    async def home(self, r: Request) -> None:
        p, course = r.person, self.course
        if not p:
            return await self.identity_preview(r)
        step = p["step"]
        renamed = p["alias"] != self._alias(r)
        rename = [[btn("Использовать имя из Telegram", "rename")]] if renamed else []
        if step < 0:
            await self.core.send(
                r.uid,
                f"Заявка на имя «{p['alias']}» ждёт подтверждения преподавателя.",
                [[btn("Проверить статус", "home")], *rename, [btn("Отозвать заявку", "withdraw")]],
            )
            return
        text = [course.rank_line(step)]
        if step < course.interviews:
            text.append("Текущий спринт — " + course.label(step))
        elif step == course.interviews:
            text.append(course.label(step))
        job = self.db.job(r.uid) if step == course.employed else None
        if job:
            shown = "Должность видна группе" if job["visible"] else "Должность скрыта от группы"
            text += ["💼 " + job["title"], shown]
        total = len(course.stages)
        done = min(step, total)
        bar = "".join("🟩" if i < done else "🟧" if i == step else "⬜" for i in range(total))
        medals = self.db.scalar("SELECT COUNT(*) FROM earned WHERE person=?", r.uid)
        text += [
            "",
            bar,
            f"Пройдено этапов: {done} из {total}",
            *self.core.activity.summary(r.uid),
            f"🎖 Медалей: {medals}   |   🏅 Номинаций: {self.core.quiz.awards.count(r.uid)}",
        ]
        keys = [
            [btn("Вопрос дня", "daily"), btn("⚡ Блиц недели", "blitz")],
            [btn("📊 Моя активность", "stats"), btn("🏆 Рейтинги", "leaders")],
            [btn("Мой путь", "path"), AWARDS_BUTTON],
            [btn("Карта группы", "map"), btn("Кто со мной?", f"peers:{step}:0")],
            *([visibility_button(job)] if job else []),
            *rename,
        ]
        await self.core.send(r.uid, "\n".join(text), keys)

    async def path(self, r: Request) -> None:
        course, step = self.course, r.person["step"]

        def mark(i: int) -> str:
            return "✓ " if step > i else "▶ " if step == i else ""

        rows = [f"{mark(i)}{s.code} · {course.rank(i)}" for i, s in enumerate(course.stages)]
        rows.append(f"{mark(course.interviews)}Собеседования · {course.rank(course.interviews)}")
        rows.append(f"{mark(course.employed)}{course.rank(course.employed)} · Трудоустройство")
        note = "Ранг зависит только от твоего этапа. Срок обучения и медали на него не влияют."
        text = ["Мой путь", "", *rows, "", "▶ Текущий этап   ✓ Пройдено", note]
        await self.core.send(r.uid, "\n".join(text), [HOME])

    async def visibility(self, r: Request) -> None:
        job = self.db.job(r.uid)
        if r.person["step"] != self.course.employed or not job or r.arg(0) != job["token"]:
            return await self.core.stale(r.uid)
        with self.db.tx():
            self.db.run(
                "UPDATE jobs SET visible=?,token=? WHERE person=?",
                int(not job["visible"]),
                str(uuid4()),
                r.uid,
            )
            self.db.set("dirty", 1)
        if not await self.core.try_sync():
            text = "Настройка сохранена. Закреп пока не обновился. Бот повторит попытку."
        elif job["visible"]:
            text = "Должность скрыта от группы."
        else:
            text = "Должность добавлена на карту группы."
        await self.core.send(r.uid, text, [HOME])

    # Медали

    async def shelf(self, r: Request) -> None:
        if r.int(0) != r.uid:
            return await self.home(r)
        await self.core.show_shelf(r.uid, r.uid, "🎖 Мои медали", r.int(1), teacher=False)

    async def item(self, r: Request) -> None:
        if r.int(0) != r.uid:
            return await self.home(r)

        def share(medal) -> list:
            can_share = medal["at"] and self._shareable(r.uid, medal["id"])
            return [[btn("Поделиться медалью", f"share:{medal['id']}")]] if can_share else []

        await self.core.show_medal(r.uid, r.uid, r.int(1), share)

    def _shareable(self, uid: int, mid: int | None) -> bool:
        if not self.db.val("group"):
            return False
        earned = self.db.get("SELECT 1 FROM earned WHERE person=? AND medal=?", uid, mid)
        shared = self.db.get("SELECT 1 FROM shares WHERE person=? AND medal=?", uid, mid)
        return earned is not None and shared is None

    def _share_text(self, r: Request) -> str:
        medal = self.db.medal(r.int(0))
        return f"🏅 {r.person['alias']} получает медаль «{medal['title']}»!\nПройдена тема {medal['topic']}."

    async def share(self, r: Request) -> None:
        if not self._shareable(r.uid, r.int(0)):
            return await self.core.stale(r.uid)
        button = btn("Поделиться с группой", f"post:{r.int(0)}:{self.db.val('group')}")
        text = "Опубликовать в учебной группе?\n\n" + self._share_text(r)
        await self.core.send(r.uid, text, [[button], HOME])

    async def post(self, r: Request) -> None:
        # Группа в кнопке: за время раздумий преподаватель мог подключить другую.
        if not self._shareable(r.uid, r.int(0)) or r.arg(1) != self.db.val("group"):
            return await self.core.stale(r.uid)
        payload = {"chat_id": self.db.int_val("group"), "text": self._share_text(r)}
        if thread := self.db.int_val("thread"):
            payload["message_thread_id"] = thread
        await self.core.api("sendMessage", payload)
        self.db.run("INSERT OR IGNORE INTO shares VALUES(?,?)", r.uid, r.int(0))
        await self.core.send(r.uid, "Достижение опубликовано.", [HOME])
