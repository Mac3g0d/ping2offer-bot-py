"""Меню преподавателя: заявки, этапы, медали, собеседования, должности, группа."""

import re
from sqlite3 import Row
from uuid import uuid4

from .awards import INTERVIEW_XP
from .core import Core, Request, visibility_button
from .text import AWARDS_BUTTON, HOME, btn, clean, paged

MEDAL_LIMITS = (26, 35, 360)
JOB_LIMIT = 64


def card(uid: int) -> list[dict[str, str]]:
    return [btn("Карточка ученика", f"person:{uid}")]


def xp_change(delta: int) -> str:
    return f"{'+' if delta > 0 else '−'}{INTERVIEW_XP} XP"


class Teacher:
    def __init__(self, core: Core):
        self.core = core
        self.db = core.db
        self.course = core.course
        self.quiz = core.quiz
        self._routes = {
            "map": lambda r: core.show_map(r.uid),
            "peers": lambda r: core.show_peers(r.uid, r.int(0), r.int(1)),
            "shelf": self.shelf,
            "item": self.item,
            "settings": lambda r: self.settings(r.uid),
            "link": self.link,
            "detach": self.detach,
            "unlink": self.unlink,
            "refresh": self.refresh,
            "new": self.new_medal,
            "list": lambda r: self.people(r, pending=False),
            "pending": lambda r: self.people(r, pending=True),
        }
        # Действия с карточкой: первый аргумент — ID ученика
        self._person_routes = {
            "person": self.person,
            "pick": self.pick,
            "set": self.ask_step,
            "move": self.move,
            "give": self.ask_medal,
            "grant": self.grant,
            "interviews": self.interviews,
            "iv": self.ask_interview,
            "ivok": self.save_interview,
            "job": self.ask_job,
            "savejob": self.save_job,
            "clearjob": self.ask_drop_job,
            "dropjob": self.drop_job,
            "delete": self.ask_delete,
            "remove": self.remove,
        }

    async def on_text(self, r: Request) -> None:
        form = r.flow.kind if r.flow and r.text and not r.text.startswith("/") else None
        if form == "job":
            await self.job_title(r)
        elif form == "new":
            await self.save_medal(r)
        else:
            await self.home(r)

    async def on_button(self, r: Request) -> None:
        if route := self._routes.get(r.op):
            await route(r)
        elif route := self._person_routes.get(r.op):
            q = self.db.person(r.int(0))
            await (route(r, q) if q else self.core.stale(r.uid))
        elif not await self.core.activity.handle(r.uid, True, ":".join((r.op, *r.args))):
            await self.home(r)

    async def home(self, r: Request) -> None:
        n = self.db.scalar("SELECT COUNT(*) FROM people WHERE step=-1")
        group = "Группа подключена" if self.db.val("group") else "Группа пока не подключена"
        keys = [
            [btn(f"Заявки · {n}", "pending:0"), btn("Ученики", "list:0")],
            [btn("Карта группы", "map"), btn("Настройка группы", "settings")],
            [btn("🎖 Медали", "shelf:0:0"), btn("Новая медаль", "new")],
            [btn("Банк вопросов", "preview"), btn("🏆 Рейтинги", "leaders")],
        ]
        await self.core.send(r.uid, f"⚙️ Преподаватель\n{group}\nЗаявок на вход: {n}", keys)

    # Группа

    async def settings(self, uid: int) -> None:
        group = self.db.val("group")
        if group:
            text = f"Подключена группа {group}. Закрепи сообщение бота вручную."
            keys = [[btn("Обновить карту", "refresh")], [btn("Отключить группу", "detach")], HOME]
        else:
            text = (
                "Добавь бота в группу и отправь там от своего имени "
                f"/connect@{self.core.username}. Затем подтверди публикацию здесь."
            )
            keys = [HOME]
        text += "\n\nЕсли сообщение удалено, повтори команду в группе. Старый пост перестанет обновляться."
        await self.core.send(uid, text, keys)

    async def offer_link(self, uid: int, message: dict) -> None:
        """Команда /connect в группе. Подтверждение приходит в личный чат."""
        chat, group = message["chat"], self.db.int_val("group")
        if group and group != chat["id"]:
            text = "Уже подключена другая группа. Сначала отключи её в настройках."
            await self.core.send(uid, text)
            return
        thread = message.get("message_thread_id", 0) if message.get("is_topic_message") else 0
        mid = message["message_id"]
        self.core.start_flow(uid, "link", ttl=300, chat=chat["id"], thread=thread, mid=mid)
        text = (
            f"Группа «{chat.get('title') or chat['id']}» ({chat['id']}). Отправить карту с никами или именами "
            "учеников и текущими этапами? Если карта уже есть, будет создана новая копия."
        )
        await self.core.send(uid, text, [[btn("Опубликовать карту", f"link:{chat['id']}:{mid}")], HOME])

    async def link(self, r: Request) -> None:
        f, group = r.flow, self.db.int_val("group")
        chat = r.int(0)
        if not f or f.kind != "link" or f["chat"] != chat or f["mid"] != r.int(1) or group not in (0, chat):
            return await self.core.stale(r.uid)
        await self.core.publish_board(chat, f["thread"])
        text = "Карта отправлена. Закрепи её в группе вручную. В дальнейшем я буду редактировать этот пост."
        await self.core.send(r.uid, text, [HOME])

    async def detach(self, r: Request) -> None:
        text = "Прекратить обновления? Старое сообщение останется в группе. Удали его вручную при необходимости."
        button = btn("Отключить", f"unlink:{self.db.val('group')}:{self.db.val('post')}")
        await self.core.send(r.uid, text, [[button], HOME])

    async def unlink(self, r: Request) -> None:
        if r.arg(0) != self.db.val("group") or r.arg(1) != self.db.val("post"):
            return await self.core.stale(r.uid)
        with self.db.tx():
            self.db.set("group", "")
            self.db.set("post", "")
            # Согласие на показ должности относилось к отключённой группе.
            self.db.run("UPDATE jobs SET visible=0,token=hex(randomblob(16))")
        await self.settings(r.uid)

    async def refresh(self, r: Request) -> None:
        self.db.set("dirty", 1)
        await self.core.sync()
        await self.settings(r.uid)

    # Медали

    async def new_medal(self, r: Request) -> None:
        self.core.start_flow(r.uid, "new")
        text = (
            "Отправь одним сообщением три поля через вертикальную черту.\n\n"
            "Тема | Название медали | Условие получения\n\n"
            "Пример\nDNS | Именной сервер | Настроить локальную зону и проверить ответ."
        )
        await self.core.send(r.uid, text, [HOME])

    async def save_medal(self, r: Request) -> None:
        fields = [clean(f) for f in r.text.split("|")]
        valid = len(fields) == 3 and all(f and len(f) <= limit for f, limit in zip(fields, MEDAL_LIMITS, strict=True))
        if not valid or not self.db.add_medal(*fields):
            text = "Нужны три поля через | . Тема должна быть новой. Лимиты — 26, 35 и 360 знаков. Попробуй ещё раз."
        else:
            self.core.flows.pop(r.uid, None)
            text = f"Добавлена медаль «{fields[1]}». Она появилась у всех в коллекции."
        await self.core.send(r.uid, text, [HOME])

    async def shelf(self, r: Request) -> None:
        q = self.db.person(r.int(0))
        if r.int(0) != 0 and (not q or q["step"] < 0):
            return await self.core.stale(r.uid)
        title = f"🎖 Медали · {q['alias']}" if q else "🎖 Каталог медалей"
        await self.core.show_shelf(r.uid, q["id"] if q else 0, title, r.int(1), teacher=True)

    async def item(self, r: Request) -> None:
        q = self.db.person(r.int(0))
        if r.int(0) != 0 and (not q or q["step"] < 0):
            return await self.core.stale(r.uid)

        def give(medal: Row) -> list:
            if not q or medal["at"]:
                return []
            return [[btn(f"Выдать медаль ученику {q['alias']}", f"give:{q['id']}:{medal['id']}")]]

        await self.core.show_medal(r.uid, q["id"] if q else 0, r.int(1), give)

    async def ask_medal(self, r: Request, q: Row) -> None:
        medal = self.db.medal(r.int(1))
        if not medal or q["step"] < 0:
            return await self.core.stale(r.uid)
        text = f"Выдать «{medal['title']}»? Получатель: {q['alias']}."
        button = btn("Подтвердить выдачу", f"grant:{q['id']}:{medal['id']}")
        await self.core.send(r.uid, text, [[button], card(q["id"])])

    async def grant(self, r: Request, q: Row) -> None:
        medal = self.db.medal(r.int(1))
        if not medal or q["step"] < 0:
            return await self.core.stale(r.uid)
        keys = [card(q["id"]), HOME]
        if not self.db.award(q["id"], medal["id"]):
            await self.core.send(r.uid, "Эта медаль уже выдана.", keys)
            return
        sent = await self.core.notify(
            q["id"],
            f"🏅 Новая медаль «{medal['title']}» за тему {medal['topic']}!\nПосмотри коллекцию в профиле.",
            [[AWARDS_BUTTON], HOME],
        )
        status = "Ученик получил личное сообщение." if sent else "Уведомление не доставлено."
        await self.core.send(r.uid, f"Медаль «{medal['title']}» выдана. {status}", keys)

    # Ученики и этапы

    async def people(self, r: Request, pending: bool) -> None:
        where = "step=-1" if pending else "step>=0"
        rows = []
        for p in self.db.all(f"SELECT * FROM people WHERE {where} ORDER BY alias"):  # noqa: S608
            stage = "" if pending else " · " + (self.course.code(p["step"]) or self.course.label(p["step"]))
            rows.append([btn(p["alias"] + stage, f"person:{p['id']}")])
        title = "Заявки" if pending else "Ученики"
        await self.core.send(r.uid, f"{title} · {len(rows)}", paged(rows, r.int(0), r.op + ":"))

    async def person(self, r: Request, q: Row) -> None:
        course, uid, step = self.course, q["id"], q["step"]
        keys = []
        if 0 <= step <= course.interviews:
            if step == course.interviews:
                action = "Отметить трудоустройство"
            elif step == course.interviews - 1:
                action = "Завершить спринт 4"
            else:
                action = "Зачесть защиту " + course.stages[step].code
            keys.append([btn(action, f"set:{uid}:{q['revision']}:{step + 1}:pass")])
        keys.append([btn("Зачислить на текущий этап" if step < 0 else "Изменить этап", f"pick:{uid}")])
        text = f"{q['alias']} · {course.label(step)}"
        if step >= 0:
            n = self.quiz.awards.interviews(uid, self.quiz.local(uid).month)
            keys.append([btn("Выдать медаль", f"shelf:{uid}:0")])
            keys.append([btn(f"Собеседования · {n}", f"interviews:{uid}")])
            text += "\n" + course.rank_line(step)
        if step == course.employed:
            job = self.db.job(uid)
            keys.append([btn("Изменить должность" if job else "Указать должность", f"job:{uid}")])
            if job:
                keys.append([btn("Удалить должность", f"clearjob:{uid}")])
                text += f"\n💼 {job['title']}" + (" · на карте" if job["visible"] else " · скрыто от группы")
        keys += [[btn("Отклонить заявку" if step < 0 else "Удалить ученика", f"delete:{uid}")], HOME]
        text += f"\nTelegram ID: {uid}"
        if step < 0:
            text += "\nСверь ID с учеником перед зачислением."
        await self.core.send(r.uid, text, keys)

    async def pick(self, r: Request, q: Row) -> None:
        steps = range(self.course.employed + 1)
        keys = [[btn(self.course.label(s), f"set:{q['id']}:{q['revision']}:{s}")] for s in steps]
        text = f"{q['alias']} · Выбери текущий этап. Все предыдущие будут считаться пройденными."
        await self.core.send(r.uid, text, [*keys, card(q["id"])])

    async def ask_step(self, r: Request, q: Row) -> None:
        revision, step = r.int(1), r.int(2)
        valid = step is not None and 0 <= step <= self.course.employed
        if not valid or revision != q["revision"] or q["step"] == step:
            return await self.core.stale(r.uid)
        label = self.course.label
        text = (
            f"{q['alias']}\nСейчас: {label(q['step'])}\nПосле изменения: {label(step)}\n"
            f"{self.course.rank_line(step)}\n\nЭтап будет виден в группе."
        )
        if q["step"] == self.course.employed and self.db.job(q["id"]):
            text += "\nПри смене этапа должность будет удалена."
        suffix = ":pass" if r.arg(3) == "pass" else ""
        button = btn("Подтвердить", f"move:{q['id']}:{revision}:{step}{suffix}")
        await self.core.send(r.uid, text, [[button], card(q["id"])])

    async def move(self, r: Request, q: Row) -> None:
        course, uid, old, new = self.course, q["id"], q["step"], r.int(2)
        if not self.db.move(uid, r.int(1), new):
            return await self.core.stale(r.uid)
        self.quiz.record(uid, old, new, defense=r.arg(3) == "pass")
        synced = await self.core.try_sync()

        passed = 0 <= old < course.interviews and new == old + 1
        if old < 0:
            head = "Заявка принята!"
        elif new == course.employed:
            head = "Поздравляем с трудоустройством!"
        else:
            head = f"✓ Зачтено — {course.stages[old].award}" if passed else "Этап обновлён."
        promoted = passed and course.rank(new) != course.rank(old)
        text = [head, f"Новый ранг — {course.rank(new)}" if promoted else course.rank_line(new)]
        if new != course.employed:
            text.append(course.label(new))
        keys = [HOME]
        if old < 0:
            text += ["", "Вопрос дня приходит в 10:00. По умолчанию используется Москва. Выбери свой пояс."]
            keys.insert(0, [btn("🕙 Часовой пояс", "zone")])
        sent = await self.core.notify(uid, "\n".join(text), keys)

        report = f"{q['alias']} · {course.label(new)}\n{course.rank_line(new)}"
        if not synced:
            report += "\nИзменение сохранено, но карта не обновилась. Проверь настройки группы."
        if not sent:
            report += "\nЛичное уведомление не доставлено."
        job = [[btn("Указать должность", f"job:{uid}")]] if new == course.employed else []
        await self.core.send(r.uid, report, [*job, card(uid), HOME])

    async def ask_delete(self, r: Request, q: Row) -> None:
        text = f"Удалить запись «{q['alias']}», прогресс и все награды без возможности отмены?"
        button = btn("Подтвердить удаление", f"remove:{q['id']}:{q['revision']}:{q['joined']}")
        await self.core.send(r.uid, text, [[button], card(q["id"])])

    async def remove(self, r: Request, q: Row) -> None:
        if q["revision"] != r.int(1) or q["joined"] != r.int(2):
            return await self.home(r)
        with self.db.tx():
            self.db.run("DELETE FROM people WHERE id=?", q["id"])
            self.db.set("dirty", 1)
        synced = await self.core.try_sync()
        note = "" if synced else " Карта пока не обновилась. Бот повторит попытку."
        await self.core.send(r.uid, "Запись удалена." + note, [HOME])

    # Собеседования

    async def interviews(self, r: Request, q: Row) -> None:
        if q["step"] < 0:
            return await self.home(r)
        uid = q["id"]
        month = self.quiz.local(uid).month
        n = self.quiz.awards.interviews(uid, month)
        nonce = self.core.start_flow(r.uid, "interviews", target=uid, n=n, month=month)
        choices = [btn("Добавить 1", f"iv:{uid}:{nonce}:1")]
        if n:
            choices.append(btn("Убрать 1", f"iv:{uid}:{nonce}:-1"))
        text = (
            f"{q['alias']} · Собеседования · {month}\nПодтверждено за месяц · {n}\n"
            f"В общем рейтинге · +{n * INTERVIEW_XP} XP\n\n"
            "Учитывай каждую состоявшуюся встречу с работодателем один раз. "
            "В конце месяца все лидеры получат ещё по 100 XP."
        )
        await self.core.send(r.uid, text, [choices, card(uid), HOME])

    def _interview_valid(self, r: Request, q: Row, kind: str) -> bool:
        """Форма актуальна: тот же ученик, месяц не сменился, число никто не изменил."""
        month = self.quiz.local(q["id"]).month
        n = self.quiz.awards.interviews(q["id"], month)
        return q["step"] >= 0 and r.confirmed(kind, r.arg(1), target=q["id"], month=month, n=n)

    async def ask_interview(self, r: Request, q: Row) -> None:
        delta = r.int(2)
        if not self._interview_valid(r, q, "interviews") or delta not in (1, -1) or r.flow["n"] + delta < 0:
            return await self.core.stale(r.uid)
        uid, n, month = q["id"], r.flow["n"], r.flow["month"]
        nonce = self.core.start_flow(r.uid, "ivok", target=uid, n=n, month=month, next=n + delta)
        text = (
            f"{q['alias']} · {month}\nСобеседования за месяц · {n} → {n + delta}\n"
            f"Общий рейтинг · {xp_change(delta)}\nУченик получит уведомление."
        )
        again = [btn("Собеседования", f"interviews:{uid}")]
        await self.core.send(r.uid, text, [[btn("Подтвердить", f"ivok:{uid}:{nonce}")], again, card(uid)])

    async def save_interview(self, r: Request, q: Row) -> None:
        uid = q["id"]
        if not self._interview_valid(r, q, "ivok") or not self.quiz.awards.confirm(
            uid, r.flow["month"], r.flow["next"]
        ):
            return await self.core.stale(r.uid)
        text = (
            f"💼 Собеседования · {r.flow['month']}\nПодтверждено за месяц · {r.flow['next']}\n"
            f"Общий рейтинг · {xp_change(r.flow['next'] - r.flow['n'])}"
        )
        sent = await self.core.notify(uid, text, [[AWARDS_BUTTON], HOME])
        report = f"{q['alias']}\n{text}" + ("" if sent else "\nУведомление не доставлено.")
        again = [btn("Собеседования", f"interviews:{uid}")]
        await self.core.send(r.uid, report, [again, card(uid), HOME])

    # Должность выпускника

    async def ask_job(self, r: Request, q: Row) -> None:
        if q["step"] != self.course.employed:
            return await self.home(r)
        self.core.start_flow(r.uid, "job", target=q["id"], revision=q["revision"])
        text = f"Укажи должность выпускника {q['alias']} без названия компании. Например, Network Operations Engineer."
        await self.core.send(r.uid, text, [card(q["id"]), HOME])

    async def job_title(self, r: Request) -> None:
        q = self.db.person(r.flow["target"])
        if not q or q["revision"] != r.flow["revision"] or q["step"] != self.course.employed:
            return await self.core.stale(r.uid)
        title = clean(r.text)
        forbidden = re.search(r"[@<>\r\n]|https?:", r.text, re.IGNORECASE)
        if forbidden or len(title) > JOB_LIMIT or not any(c.isalpha() for c in title):
            text = "Введи только должность одной строкой до 64 знаков, без ссылок и названия компании."
            await self.core.send(r.uid, text, [HOME])
            return
        nonce = self.core.start_flow(r.uid, "savejob", target=q["id"], revision=q["revision"], title=title)
        text = (
            f"{q['alias']} · {title}\n\nУченик получит должность в личном профиле и сам решит, показывать ли её группе."
        )
        await self.core.send(r.uid, text, [[btn("Сохранить должность", f"savejob:{q['id']}:{nonce}")], HOME])

    async def save_job(self, r: Request, q: Row) -> None:
        if q["step"] != self.course.employed:
            return await self.home(r)
        if not r.confirmed("savejob", r.arg(1), target=q["id"], revision=q["revision"]):
            return await self.core.stale(r.uid)
        note = await self._change_job(q["id"], r.flow["title"])
        job = self.db.job(q["id"])
        text = (
            f"🎓 Alumni\n💼 {job['title']}\n\n"
            "Должность скрыта от группы. Ты можешь показать её на карте и позже снова скрыть."
        )
        sent = await self.core.notify(q["id"], text, [visibility_button(job), HOME])
        await self._job_report(r, q, "Должность сохранена в личном профиле." + note, sent)

    async def ask_drop_job(self, r: Request, q: Row) -> None:
        if q["step"] != self.course.employed:
            return await self.home(r)
        job = self.db.job(q["id"])
        if not job:
            return await self.core.stale(r.uid)
        text = f"Удалить должность из профиля {q['alias']} и с карты группы?"
        button = btn("Удалить должность", f"dropjob:{q['id']}:{job['token']}")
        await self.core.send(r.uid, text, [[button], card(q["id"])])

    async def drop_job(self, r: Request, q: Row) -> None:
        if q["step"] != self.course.employed:
            return await self.home(r)
        job = self.db.job(q["id"])
        if not job or job["token"] != r.arg(1):
            return await self.core.stale(r.uid)
        note = await self._change_job(q["id"], None)
        sent = await self.core.notify(q["id"], "Должность удалена из твоего профиля.")
        await self._job_report(r, q, "Должность удалена." + note, sent)

    async def _change_job(self, uid: int, title: str | None) -> str:
        """Новая должность всегда скрыта. Возвращает примечание, если карта не обновилась."""
        before = self.db.job(uid)
        was_visible = before is not None and before["visible"]
        with self.db.tx():
            if title is None:
                self.db.run("DELETE FROM jobs WHERE person=?", uid)
            else:
                self.db.run("INSERT OR REPLACE INTO jobs(person,title,token) VALUES(?,?,?)", uid, title, str(uuid4()))
            self.db.run("UPDATE people SET revision=revision+1 WHERE id=?", uid)
            if was_visible:
                self.db.set("dirty", 1)
        if was_visible and not await self.core.try_sync():
            return " Закреп обновится позже."
        return ""

    async def _job_report(self, r: Request, q: Row, text: str, sent: bool) -> None:
        text += "" if sent else " Уведомление не доставлено."
        await self.core.send(r.uid, text, [card(q["id"]), HOME])
