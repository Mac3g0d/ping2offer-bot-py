"""Экраны учебной активности: вопросы, XP, рейтинги, номинации, часовой пояс и рассылка."""

import asyncio
import json
from collections.abc import Awaitable, Callable

from .awards import INTERVIEW_XP, NOMINATIONS
from .clock import CITIES, calendar, month_title, previous_month, russian_zone, shift, zone_name
from .quiz import BANK, BLITZ_SIZE, BLOCKED, DAILY_XP, SECTIONS, Blitz, Kind, Quiz, bonus, cycle_day
from .telegram import TelegramError
from .text import AWARDS_BUTTON, HOME, Keyboard, arrows, btn, chunks, clamp_page, russian_key, to_int

type Send = Callable[[int, str, Keyboard], Awaitable[object]]

LETTERS = "АБВ"
ZONE_ROW = [btn("🕙 Часовой пояс", "zone")]
AWARDS_ROW = [AWARDS_BUTTON]
LEADERS_PAGE = 15
HISTORY_PAGE = 12
SEND_FROM, SEND_UNTIL = "10:00", "21:00"

XP_HELP = """💡 Как получить XP?

📅 Вопрос дня
У тебя одна попытка до полуночи по местному времени. Если рассылка включена и ты ещё не ответил, вопрос придёт в 10:00.

🔥 XP за верный ответ с учётом серии
Дни 1–2 · 10 XP
Дни 3–10 · 15 XP
Дни 11–20 · 20 XP
Дни 21–30 · 25 XP

Ошибка даёт 0 XP, но сохраняет серию. Если пропустить день, серия прервётся. На 31-й день серия продолжается, а за верный ответ снова дают 10 XP.

⚡ Блиц недели
С понедельника по воскресенье у всех 5 общих вопросов. Можно проходить по частям. За каждый верный ответ +5 XP, максимум 25 XP. Блиц не влияет на серию.

🏅 Номинации и собеседования
За каждое подтверждённое собеседование сразу +20 XP. В конце месяца лидерам по собеседованиям ещё +100 XP, за вклад в сообщество +50 XP, за остальные номинации по +10 XP.

🏆 Рейтинги
В месячном рейтинге учитываются только вопросы дня и блицы. Каждый месяц все начинают с нуля. В общий рейтинг также идут XP за собеседования и номинации. Ранг зависит от этапа курса."""  # noqa: E501


def blitz_summary(b: Blitz) -> str:
    if not b.n:
        return "⚡ Блиц недели · ещё не начат"
    if not b.done:
        return f"⚡ Блиц · пройдено {b.n}/{BLITZ_SIZE} · верно {b.correct} · {b.xp} XP"
    return f"⚡ Блиц завершён · {b.correct}/{BLITZ_SIZE} верно · {b.xp} XP"


def result_links() -> Keyboard:
    return [
        [btn("📊 Моя активность", "stats"), btn("🏆 Рейтинги", "leaders")],
        [btn("Разобрать ошибки", "errors")],
        HOME,
    ]


class Activity:
    def __init__(
        self,
        quiz: Quiz,
        send: Send,
        username: str,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self.quiz = quiz
        self.db = quiz.db
        self.awards = quiz.awards
        self.send = send
        self.username = username
        self.sleep = sleep
        self._ticking = False
        self._routes = {
            "daily": lambda uid, x, y: self.present(uid, "day"),
            "blitz": lambda uid, x, y: self.present(uid, "week"),
            "answer": self.answer,
            "stats": lambda uid, x, y: self.send(uid, XP_HELP, self._xp_keys()) if x == "xp" else self.stats(uid),
            "errors": lambda uid, x, y: self.review(uid, to_int(x)),
            "awards": lambda uid, x, y: self.personal_awards(uid, x, to_int(y)),
            "zone": lambda uid, x, y: self.zone_menu(uid),
            "offset": lambda uid, x, y: self.zone_menu(uid),
            "city": self._city,
            "utc": lambda uid, x, y: self.change_zone(uid, f"{x}:00"),
            "on": lambda uid, x, y: self.mute(uid, False),
            "off": lambda uid, x, y: self.mute(uid, True),
        }

    async def handle(self, uid: int, admin: bool, data: str) -> bool:
        """Обрабатывает нажатие. False, если действие не относится к активности."""
        op, x, y, *_ = [*data.split(":"), "", ""]
        if op == "leaders":
            await self.leaders(uid, x or "month", to_int(y))
        elif op == "honors":
            await self.honors(uid, x)
        elif admin and op == "preview":
            return await self.preview(uid, to_int(x), to_int(y) or 0)
        elif not admin and op in self._routes:
            await self._routes[op](uid, x, y)
        else:
            return False
        return True

    # Вопросы

    async def present(self, uid: int, kind: Kind, auto: bool = False) -> None:
        rows = self.quiz.issue(uid, kind)
        today = self.quiz.local(uid)
        daily = kind == "day"
        if not rows:
            if not auto:
                await self.send(uid, "После смены пояса дождись начала следующего периода.", [ZONE_ROW, HOME])
            return
        blitz = self.quiz.blitz(uid, today)
        row = next((r for r in rows if r["answered"] is None), None)
        if not row:
            if auto:
                return
            if daily:
                return await self.result(uid, rows[0], again=True)
            text = f"{blitz_summary(blitz)}\nСледующий блиц откроется {shift(today.week, 7)}."
            await self.send(uid, text, result_links())
            return
        q = json.loads(row["body"])
        if daily:
            title = f"Вопрос дня · {row['section']} · {today.day}"
            footer = "Одна попытка до полуночи · " + zone_name(today.zone)
        else:
            title = f"⚡ Блиц · {row['slot'] + 1}/{BLITZ_SIZE} · до конца {shift(today.week, 6)}"
            footer = "Одна попытка · 5 XP за верный ответ"
        options = [f"{letter}. {text}" for letter, text in zip(LETTERS, q["options"], strict=True)]
        keys = [[btn(letter, f"answer:{row['token']}:{i}") for i, letter in enumerate(LETTERS)]]
        if daily:
            if not blitz.done:
                keys.append([btn(f"⚡ Блиц недели · {blitz.n}/{BLITZ_SIZE}", "blitz")])
            if auto or not self.quiz.prefs(uid).saved:
                keys.append(ZONE_ROW)
        await self.send(uid, "\n".join([title, "", q["prompt"], "", *options, "", footer]), [*keys, HOME])

    async def answer(self, uid: int, token: str, choice: str) -> None:
        checked = self.quiz.check(uid, token, int(choice)) if choice in ("0", "1", "2") else None
        if not checked:
            await self.send(uid, "Этот вопрос уже закрыт или принадлежит другому участнику.", [HOME])
            return
        row, again = checked
        await self.result(uid, row, again)

    async def result(self, uid: int, row, again: bool) -> None:
        blitz = self.quiz.blitz(uid, self.quiz.local(uid))
        daily = row["kind"] == "day"
        text: list[str] = []
        keys: Keyboard = []
        if again and daily:
            text += ["✅ Ответ за сегодня уже учтён.", ""]
        else:
            q = json.loads(row["body"])
            head = "Ответ уже учтён." if again else "✅ Верно!" if row["correct"] else "Ответ неверный."
            text += [head, q["prompt"], "Твой ответ — " + q["options"][row["choice"]]]
            if not row["correct"]:
                text.append("Верный ответ — " + q["options"][q["key"]])
            text += [q["note"], ""]
        if daily:
            extra = bonus(row["streak"])
            if row["correct"]:
                text.append(f"+{row['xp']} XP" + (f" (10 + {extra} за серию)" if extra else ""))
            else:
                text.append("0 XP · Ответ засчитан в серию.")
            text.append(f"🔥 Серия · {row['streak']} дн.   |   Цикл · {cycle_day(row['streak'])}/30")
            if not blitz.done:
                keys.append([btn(f"⚡ Блиц недели · {blitz.n}/{BLITZ_SIZE}", "blitz")])
        else:
            text += [f"За ответ · {row['xp']} XP", blitz_summary(blitz)]
            if not blitz.done:
                keys.append([btn(f"Дальше · {blitz.n + 1}/{BLITZ_SIZE}", "blitz")])
        await self.send(uid, "\n".join(text), [*keys, *result_links()])

    async def review(self, uid: int, page: int | None) -> None:
        n = max(0, page or 0)
        row = self.db.get(
            "SELECT * FROM quiz WHERE person=? AND correct=0 ORDER BY answered DESC,rowid DESC LIMIT 1 OFFSET ?",
            uid, n,
        )  # fmt: skip
        if not row:
            await self.send(uid, "Ошибок пока нет. Здесь появятся вопросы с разбором.", [HOME])
            return
        count = self.db.scalar("SELECT count(*) FROM quiz WHERE person=? AND correct=0", uid)
        q = json.loads(row["body"])
        text = [
            f"Разбор · {n + 1}/{count} · {row['answered']}",
            q["prompt"],
            "Твой ответ — " + q["options"][row["choice"]],
            "Верный ответ — " + q["options"][q["key"]],
            q["note"],
        ]
        keys = [*arrows(n, count, "errors:"), [btn("Моя активность", "stats")], HOME]
        await self.send(uid, "\n\n".join(text), keys)

    async def preview(self, uid: int, section: int | None, index: int) -> bool:
        """Банк вопросов для преподавателя."""
        if section is None or not 0 <= section < len(SECTIONS):
            keys = [
                [btn(f"{'Общий блиц' if s == 'common' else s} · {len(BANK[s])}", f"preview:{i}:0")]
                for i, s in enumerate(SECTIONS)
            ]
            text = "Банк вопросов · выбери раздел. Знакомство с вопросами не даёт XP."
            await self.send(uid, text, [*keys, HOME])
            return True
        code = SECTIONS[section]
        rows = BANK[code]
        if not 0 <= index < len(rows):
            return False
        prompt, correct, wrong1, wrong2, note = rows[index]
        text = [
            f"{code} · {index + 1}/{len(rows)}",
            prompt,
            "✓ " + correct,
            "• " + wrong1,
            "• " + wrong2,
            note,
        ]
        nav = arrows(index, len(rows), f"preview:{section}:", "Предыдущий", "Следующий")
        await self.send(uid, "\n".join(text), [*nav, [btn("Все разделы", "preview")], HOME])
        return True

    # Активность и XP

    def summary(self, uid: int) -> list[str]:
        today = self.quiz.local(uid)
        points = self.quiz.points(uid, today)
        return [
            "",
            f"🔥 Серия · {self.quiz.streak(uid, today)} дн.",
            f"XP за месяц · {points.monthly}   |   Всего · {points.total}",
        ]

    async def stats(self, uid: int) -> None:
        today = self.quiz.local(uid)
        streak, points = self.quiz.streak(uid, today), self.quiz.points(uid, today)
        last = self.quiz.last_daily(uid)
        done = last is not None and last["period"] == today.day
        total, good, best = self.db.get(
            "SELECT count(*), coalesce(sum(correct),0), coalesce(max(streak),0) FROM quiz "
            "WHERE person=? AND kind='day' AND answered IS NOT NULL",
            uid,
        )
        text = [
            "📊 Моя активность · " + zone_name(today.zone),
            "Сегодня · " + ("ответ принят" if done else "вопрос открыт"),
            f"Вопросы дня · {good} верных из {total}",
            f"🔥 Серия · {streak} дн.   |   Рекорд · {best}",
            f"Следующий верный ответ · {DAILY_XP + bonus(streak + 1)} XP (день цикла {cycle_day(streak + 1)})",
            blitz_summary(self.quiz.blitz(uid, today)),
            "",
            f"За месяц · {points.monthly} XP",
            f"За всё время · {points.total} XP",
        ]
        keys = [
            [btn("Вопрос дня", "daily"), btn("⚡ Блиц", "blitz")],
            [btn("Мои ошибки", "errors"), btn("🏆 Рейтинги", "leaders")],
            [btn("Как получить XP?", "stats:xp"), *ZONE_ROW],
            HOME,
        ]
        await self.send(uid, "\n".join(text), keys)

    @staticmethod
    def _xp_keys() -> Keyboard:
        return [
            [btn("Условия номинаций", "honors:rules")],
            [btn("🕙 Сменить часовой пояс", "zone")],
            [btn("📊 Моя активность", "stats")],
            HOME,
        ]

    # Рейтинги и номинации

    async def leaders(self, uid: int, mode: str, page: int | None) -> None:
        month = self.quiz.local(uid).month
        if mode == "prev":
            month = previous_month(month)
        period = "" if mode == "all" else month
        self.awards.settle()
        scores = self.db.all(
            "SELECT p.id, p.alias, sum(q.xp) AS xp FROM earned_xp q JOIN people p ON p.id=q.person "
            "WHERE (?='' OR q.period=?) AND p.step>=0 GROUP BY p.id HAVING sum(q.xp)>0 "
            "ORDER BY xp DESC, p.alias, p.id",
            period, period,
        )  # fmt: skip
        # Равный результат делит одно место, следующее идёт подряд.
        places = {xp: i for i, xp in enumerate(dict.fromkeys(s["xp"] for s in scores), 1)}
        text = ["🏆 " + (month_title(period) if period else "За всё время")]
        if me := next((s for s in scores if s["id"] == uid), None):
            text.append(f"Твоё место · {places[me['xp']]}   |   {me['xp']} XP")
        text.append("")
        pages = chunks(scores, LEADERS_PAGE)
        current = clamp_page(page, len(pages))
        for s in pages[current] if pages else []:
            place = places[s["xp"]]
            medal = "🥇🥈🥉"[place - 1] if place <= 3 else f"{place}."
            text.append(f"{medal} {s['alias']} · {s['xp']} XP" + ("  ← ты" if s["id"] == uid else ""))
        if not scores:
            text.append("Пока нет набранных XP.")
        keys = [
            *arrows(current, len(pages), f"leaders:{mode}:"),
            [btn("За месяц", "leaders:month"), btn("За всё время", "leaders:all")],
            [btn("Прошлый месяц", "leaders:prev")],
            [btn("Номинации", "honors:" + ("prev" if mode == "prev" else "month"))],
            HOME,
        ]
        await self.send(uid, "\n".join(text), keys)

    async def honors(self, uid: int, mode: str) -> None:
        if mode == "rules":
            return await self.honor_rules(uid)
        prev = mode == "prev"
        month = self.quiz.local(uid).month
        if prev:
            month = previous_month(month)
        other = btn("Текущий месяц", "honors:month") if prev else btn("Прошлый месяц", "honors:prev")
        keys = [[other], [btn("Условия номинаций", "honors:rules")], [btn("Рейтинги", "leaders")], HOME]
        if month < self.awards.start:
            text = f"Первый месяц в истории наград — {month_title(self.awards.start)}."
            await self.send(uid, text, keys)
            return
        closed, winners = self.awards.results(month)
        status = (
            "Итоги месяца · бонусы начислены" if closed else "Предварительные результаты · итоги 1-го числа в 01:00 МСК"
        )
        text = ["🏅 Номинации · " + month_title(month), status, "", "Достижения"]
        for kind, nomination in NOMINATIONS.items():
            if kind == "leader":
                text += ["", "Лидеры месяца"]
            people = sorted((w for w in winners if w.kind == kind), key=lambda w: russian_key(w.alias))
            shown = people[:6]
            me = next((w for w in people if w.person == uid), None)
            if me and me not in shown:
                shown[5] = me
            names = ", ".join(w.alias for w in shown)
            if len(people) > 6:
                names += f" и ещё {len(people) - 6}"
            text += [f"{nomination.title} · +{people[0].xp if people else nomination.xp} XP", names or "—"]
        text += [
            "",
            "При равенстве результатов награду получают все лидеры. Бонусы идут только в общий рейтинг.",
            "",
            "Чтобы поблагодарить ученика, ответь на его сообщение в группе командой "
            f"/thanks@{self.username}. Каждого можно поблагодарить раз в месяц.",
        ]
        await self.send(uid, "\n".join(text), keys)

    async def honor_rules(self, uid: int) -> None:
        text = ["🏅 Условия номинаций", "", "Достижения получают все, кто выполнил условие."]
        for kind, nomination in NOMINATIONS.items():
            if kind == "leader":
                text += ["", "В соревнованиях побеждают все, кто делит лучший результат выше нуля."]
            text += ["", f"{nomination.title} · +{nomination.xp} XP", nomination.rule]
        text += ["", "Итоги подводим 1-го числа в 01:00 МСК. Бонусы идут только в общий рейтинг."]
        keys = [[btn("Номинации месяца", "honors:month")]]
        if uid != self.db.int_val("owner"):
            keys.append(AWARDS_ROW)
        await self.send(uid, "\n".join(text), [*keys, HOME])

    async def personal_awards(self, uid: int, section: str, page: int | None) -> None:
        history = self.awards.history(uid)
        total = sum(r["xp"] for r in history)
        to_list = btn("🏅 Номинации", "awards:list")
        rules = [btn("Условия номинаций", "honors:rules")]
        if section == "list":
            hint = (
                "Нажми на награду, чтобы посмотреть месяцы."
                if history
                else "Здесь появятся награды после подведения итогов месяца."
            )
            text = [f"🏅 Мои номинации · {len(history)}   |   +{total} XP", "", hint]
            keys = []
            for kind, nomination in NOMINATIONS.items():
                if n := sum(r["kind"] == kind for r in history):
                    keys.append([btn(f"{nomination.title} ×{n}", f"awards:{kind}:0")])
            keys += [[btn("Номинации месяца", "honors:month")], rules, AWARDS_ROW, HOME]
        elif section in NOMINATIONS:
            nomination = NOMINATIONS[section]
            items = [r for r in history if r["kind"] == section]
            pages = chunks(items, HISTORY_PAGE)
            current = clamp_page(page, len(pages))
            text = [f"{nomination.title} ×{len(items)}", nomination.rule, ""]
            text += [f"{month_title(r['month'])} · +{r['xp']} XP" for r in (pages[current] if pages else [])]
            nav = arrows(current, len(pages), f"awards:{section}:", "Новее", "Раньше")
            keys = [*nav, [to_list], AWARDS_ROW, HOME]
        else:
            medals = self.db.scalar("SELECT count(*) FROM earned WHERE person=?", uid)
            n = self.db.scalar("SELECT coalesce(sum(n),0) FROM interviews WHERE person=?", uid)
            month = self.quiz.local(uid).month
            text = [
                "Мои награды",
                "",
                f"🎖 Медалей · {medals}",
                f"🏅 Номинаций · {len(history)}   |   +{total} XP",
                f"💼 Собеседований · {n}   |   +{n * INTERVIEW_XP} XP",
                f"За текущий месяц подтверждено · {self.awards.interviews(uid, month)}",
                "",
                "Бонусы входят только в общий рейтинг.",
            ]
            keys = [[btn("🎖 Медали", f"shelf:{uid}:0"), to_list], rules, HOME]
        await self.send(uid, "\n".join(text), keys)

    # Часовой пояс и рассылка

    async def zone_menu(self, uid: int) -> None:
        today, prefs = self.quiz.local(uid), self.quiz.prefs(uid)
        active = next(h for _, zone, h in CITIES if zone == (prefs.pending or today.zone))
        keys = []
        for row in ((1, 0), (2, 3), (4,), (5,), (7, 8), (9, 10), (11,)):
            buttons = []
            for i in row:
                name, _, hours = CITIES[i]
                name = "Новосибирск / Красноярск" if hours == 7 else name
                buttons.append(btn(f"{'✓ ' if hours == active else ''}{name} · +{hours}", f"city:{i}"))
            keys.append(buttons)
        toggle = btn("Включить рассылку", "on") if prefs.muted else btn("Отключить рассылку", "off")
        note = "\nПосле полуночи — " + zone_name(prefs.pending) if prefs.pending else ""
        text = (
            f"🕙 {zone_name(today.zone)} · {today.time}{note}\n\n"
            "Выбери часовой пояс России. Число рядом с городом — смещение от UTC.\n"
            "Вопрос дня приходит в 10:00 по местному времени."
        )
        await self.send(uid, text, [*keys, [toggle], HOME])

    async def _city(self, uid: int, x: str, _: str) -> None:
        i = to_int(x)
        await self.change_zone(uid, CITIES[i][1] if i is not None and 0 <= i < len(CITIES) else None)

    async def change_zone(self, uid: int, raw: str | None) -> None:
        zone = russian_zone(raw)
        if not zone:
            return await self.zone_menu(uid)
        later = self.quiz.set_zone(uid, zone)
        text = (
            f"Выбран пояс {zone_name(zone)} · сейчас {calendar(self.quiz.now(), zone).time}. "
            + ("Изменение вступит в силу после полуночи по прежнему времени." if later else "Настройка сохранена.")
            + " Рассылка — в 10:00 по выбранному времени."
            + (" Сейчас рассылка отключена." if self.quiz.prefs(uid).muted else "")
        )
        await self.send(uid, text, [ZONE_ROW, HOME])

    async def mute(self, uid: int, muted: bool) -> None:
        self.quiz.set_muted(uid, muted)
        text = "Рассылка выключена. Вопросы доступны в профиле." if muted else "Рассылка включена."
        await self.send(uid, text, [ZONE_ROW, HOME])

    async def tick(self) -> None:
        """Подводит итоги месяца и рассылает вопросы тем, у кого наступило 10:00."""
        if self._ticking:
            return
        self._ticking = True
        try:
            self.awards.settle()
            for row in self.db.all("SELECT id FROM people WHERE step>=0"):
                if not self._due(row["id"]):
                    continue
                if not await self._deliver(row["id"]):
                    break
                await self.sleep(0.11)  # общий лимит Telegram — 30 сообщений в секунду
        finally:
            self._ticking = False

    def _due(self, uid: int) -> bool:
        today, prefs = self.quiz.local(uid), self.quiz.prefs(uid)
        if not SEND_FROM <= today.time < SEND_UNTIL or prefs.muted:
            return False
        if (prefs.last_send or "") >= today.day or prefs.attempt > self.quiz.now():
            return False
        started = calendar(self.db.int_val("quiz_started"), today.zone)
        if started.day == today.day and started.time > SEND_FROM:
            return False
        # Пока шла рассылка, ученика могли удалить.
        if not self.db.get("SELECT 1 FROM people WHERE id=? AND step>=0", uid):
            return False
        self.quiz.ensure_prefs(uid)
        last = self.quiz.last_daily(uid)
        if last and last["period"] >= today.day:
            self._sent(uid, today.day)
            return False
        return True

    def _sent(self, uid: int, day: str) -> None:
        self.db.run("UPDATE prefs SET last_send=?,attempt=0,tries=0 WHERE person=?", day, uid)

    async def _deliver(self, uid: int) -> bool:
        """Отправляет вопрос. False, если Telegram попросил всех подождать."""
        day = self.quiz.local(uid).day
        try:
            await self.present(uid, "day", auto=True)
        except TelegramError as e:
            tries = self.quiz.prefs(uid).tries
            wait = e.retry_after or min(3600, 60 * 2 ** min(6, tries))
            self.db.run(
                "UPDATE prefs SET attempt=?,tries=tries+1,muted=max(muted,?) WHERE person=?",
                self.quiz.now() + wait * 1000, BLOCKED if e.status == 403 else 0, uid,
            )  # fmt: skip
            if e.retry_after:
                await self.sleep(e.retry_after)
                return False
        else:
            self._sent(uid, day)
        return True
