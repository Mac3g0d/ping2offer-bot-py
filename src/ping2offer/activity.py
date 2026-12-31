"""Экраны учебной активности: вопросы, XP, рейтинги, номинации, часовой пояс и рассылка."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from .awards import INTERVIEW_XP, NOMINATIONS
from .clock import CITIES, calendar, month_title, previous_month, russian_zone, shift, zone_name
from .models import Question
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


@dataclass(frozen=True)
class Viewer:
    """Кому показать экран. У преподавателя обычно нет записи ученика."""

    chat: int
    id: UUID | None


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
            "daily": lambda who, x, y: self.present(who, "day"),
            "blitz": lambda who, x, y: self.present(who, "week"),
            "answer": self.answer,
            "stats": lambda who, x, y: self.send(who.chat, XP_HELP, self._xp_keys()) if x == "xp" else self.stats(who),
            "errors": lambda who, x, y: self.review(who, to_int(x)),
            "awards": lambda who, x, y: self.personal_awards(who, x, to_int(y)),
            "zone": lambda who, x, y: self.zone_menu(who),
            "offset": lambda who, x, y: self.zone_menu(who),
            "city": self._city,
            "utc": lambda who, x, y: self.change_zone(who, f"{x}:00"),
            "on": lambda who, x, y: self.mute(who, False),
            "off": lambda who, x, y: self.mute(who, True),
        }

    async def handle(self, who: Viewer, admin: bool, data: str) -> bool:
        """Обрабатывает нажатие. False, если действие не относится к активности."""
        op, x, y, *_ = [*data.split(":"), "", ""]
        if op == "leaders":
            await self.leaders(who, x or "month", to_int(y))
        elif op == "honors":
            await self.honors(who, x)
        elif admin and op == "preview":
            return await self.preview(who, to_int(x), to_int(y) or 0)
        elif not admin and op in self._routes:
            await self._routes[op](who, x, y)
        else:
            return False
        return True

    # Вопросы

    async def present(self, who: Viewer, kind: Kind, auto: bool = False) -> None:
        rows = self.quiz.issue(who.id, kind)
        today = self.quiz.local(who.id)
        daily = kind == "day"
        if not rows:
            if not auto:
                await self.send(who.chat, "После смены пояса дождись начала следующего периода.", [ZONE_ROW, HOME])
            return
        blitz = self.quiz.blitz(who.id, today)
        row = next((r for r in rows if r.answered is None), None)
        if not row:
            if auto:
                return
            if daily:
                return await self.result(who, rows[0], again=True)
            text = f"{blitz_summary(blitz)}\nСледующий блиц откроется {shift(today.week, 7)}."
            await self.send(who.chat, text, result_links())
            return
        q = row.body
        if daily:
            title = f"Вопрос дня · {row.section} · {today.day}"
            footer = "Одна попытка до полуночи · " + zone_name(today.zone)
        else:
            title = f"⚡ Блиц · {row.slot + 1}/{BLITZ_SIZE} · до конца {shift(today.week, 6)}"
            footer = "Одна попытка · 5 XP за верный ответ"
        options = [f"{letter}. {text}" for letter, text in zip(LETTERS, q["options"], strict=True)]
        keys = [[btn(letter, f"answer:{row.token}:{i}") for i, letter in enumerate(LETTERS)]]
        if daily:
            if not blitz.done:
                keys.append([btn(f"⚡ Блиц недели · {blitz.n}/{BLITZ_SIZE}", "blitz")])
            if auto or not self.quiz.saved_prefs(who.id):
                keys.append(ZONE_ROW)
        await self.send(who.chat, "\n".join([title, "", q["prompt"], "", *options, "", footer]), [*keys, HOME])

    async def answer(self, who: Viewer, token: str, choice: str) -> None:
        checked = self.quiz.check(who.id, token, int(choice)) if choice in ("0", "1", "2") else None
        if not checked:
            await self.send(who.chat, "Этот вопрос уже закрыт или принадлежит другому участнику.", [HOME])
            return
        row, again = checked
        await self.result(who, row, again)

    async def result(self, who: Viewer, row: Question, again: bool) -> None:
        blitz = self.quiz.blitz(who.id, self.quiz.local(who.id))
        daily = row.kind == "day"
        text: list[str] = []
        keys: Keyboard = []
        if again and daily:
            text += ["✅ Ответ за сегодня уже учтён.", ""]
        else:
            q = row.body
            head = "Ответ уже учтён." if again else "✅ Верно!" if row.correct else "Ответ неверный."
            text += [head, q["prompt"], "Твой ответ — " + q["options"][row.choice]]
            if not row.correct:
                text.append("Верный ответ — " + q["options"][q["key"]])
            text += [q["note"], ""]
        if daily:
            extra = bonus(row.streak)
            if row.correct:
                text.append(f"+{row.xp} XP" + (f" (10 + {extra} за серию)" if extra else ""))
            else:
                text.append("0 XP · Ответ засчитан в серию.")
            text.append(f"🔥 Серия · {row.streak} дн.   |   Цикл · {cycle_day(row.streak)}/30")
            if not blitz.done:
                keys.append([btn(f"⚡ Блиц недели · {blitz.n}/{BLITZ_SIZE}", "blitz")])
        else:
            text += [f"За ответ · {row.xp} XP", blitz_summary(blitz)]
            if not blitz.done:
                keys.append([btn(f"Дальше · {blitz.n + 1}/{BLITZ_SIZE}", "blitz")])
        await self.send(who.chat, "\n".join(text), [*keys, *result_links()])

    async def review(self, who: Viewer, page: int | None) -> None:
        n = max(0, page or 0)
        count, row = self.quiz.mistake(who.id, n)
        if not row:
            await self.send(who.chat, "Ошибок пока нет. Здесь появятся вопросы с разбором.", [HOME])
            return
        q = row.body
        text = [
            f"Разбор · {n + 1}/{count} · {row.answered}",
            q["prompt"],
            "Твой ответ — " + q["options"][row.choice],
            "Верный ответ — " + q["options"][q["key"]],
            q["note"],
        ]
        keys = [*arrows(n, count, "errors:"), [btn("Моя активность", "stats")], HOME]
        await self.send(who.chat, "\n\n".join(text), keys)

    async def preview(self, who: Viewer, section: int | None, index: int) -> bool:
        """Банк вопросов для преподавателя."""
        if section is None or not 0 <= section < len(SECTIONS):
            keys = [
                [btn(f"{'Общий блиц' if s == 'common' else s} · {len(BANK[s])}", f"preview:{i}:0")]
                for i, s in enumerate(SECTIONS)
            ]
            text = "Банк вопросов · выбери раздел. Знакомство с вопросами не даёт XP."
            await self.send(who.chat, text, [*keys, HOME])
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
        await self.send(who.chat, "\n".join(text), [*nav, [btn("Все разделы", "preview")], HOME])
        return True

    # Активность и XP

    def summary(self, who: Viewer) -> list[str]:
        today = self.quiz.local(who.id)
        points = self.awards.points(who.id, today.month)
        return [
            "",
            f"🔥 Серия · {self.quiz.streak(who.id, today)} дн.",
            f"XP за месяц · {points.monthly}   |   Всего · {points.total}",
        ]

    async def stats(self, who: Viewer) -> None:
        today = self.quiz.local(who.id)
        streak, points = self.quiz.streak(who.id, today), self.awards.points(who.id, today.month)
        last = self.quiz.last_daily(who.id)
        done = last is not None and last.period == today.day
        total, good, best = self.quiz.daily_totals(who.id)
        text = [
            "📊 Моя активность · " + zone_name(today.zone),
            "Сегодня · " + ("ответ принят" if done else "вопрос открыт"),
            f"Вопросы дня · {good} верных из {total}",
            f"🔥 Серия · {streak} дн.   |   Рекорд · {best}",
            f"Следующий верный ответ · {DAILY_XP + bonus(streak + 1)} XP (день цикла {cycle_day(streak + 1)})",
            blitz_summary(self.quiz.blitz(who.id, today)),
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
        await self.send(who.chat, "\n".join(text), keys)

    @staticmethod
    def _xp_keys() -> Keyboard:
        return [
            [btn("Условия номинаций", "honors:rules")],
            [btn("🕙 Сменить часовой пояс", "zone")],
            [btn("📊 Моя активность", "stats")],
            HOME,
        ]

    # Рейтинги и номинации

    async def leaders(self, who: Viewer, mode: str, page: int | None) -> None:
        month = self.quiz.local(who.id).month
        if mode == "prev":
            month = previous_month(month)
        period = None if mode == "all" else month
        scores = self.awards.scores(period)
        # Равный результат делит одно место, следующее идёт подряд.
        places = {xp: i for i, xp in enumerate(dict.fromkeys(s.xp for s in scores), 1)}
        text = ["🏆 " + (month_title(period) if period else "За всё время")]
        if me := next((s for s in scores if s.person_id == who.id), None):
            text.append(f"Твоё место · {places[me.xp]}   |   {me.xp} XP")
        text.append("")
        pages = chunks(scores, LEADERS_PAGE)
        current = clamp_page(page, len(pages))
        for s in pages[current] if pages else []:
            place = places[s.xp]
            medal = "🥇🥈🥉"[place - 1] if place <= 3 else f"{place}."
            text.append(f"{medal} {s.alias} · {s.xp} XP" + ("  ← ты" if s.person_id == who.id else ""))
        if not scores:
            text.append("Пока нет набранных XP.")
        keys = [
            *arrows(current, len(pages), f"leaders:{mode}:"),
            [btn("За месяц", "leaders:month"), btn("За всё время", "leaders:all")],
            [btn("Прошлый месяц", "leaders:prev")],
            [btn("Номинации", "honors:" + ("prev" if mode == "prev" else "month"))],
            HOME,
        ]
        await self.send(who.chat, "\n".join(text), keys)

    async def honors(self, who: Viewer, mode: str) -> None:
        if mode == "rules":
            return await self.honor_rules(who)
        prev = mode == "prev"
        month = self.quiz.local(who.id).month
        if prev:
            month = previous_month(month)
        other = btn("Текущий месяц", "honors:month") if prev else btn("Прошлый месяц", "honors:prev")
        keys = [[other], [btn("Условия номинаций", "honors:rules")], [btn("Рейтинги", "leaders")], HOME]
        if month < self.awards.start:
            text = f"Первый месяц в истории наград — {month_title(self.awards.start)}."
            await self.send(who.chat, text, keys)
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
            me = next((w for w in people if w.person_id == who.id), None)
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
        await self.send(who.chat, "\n".join(text), keys)

    async def honor_rules(self, who: Viewer) -> None:
        text = ["🏅 Условия номинаций", "", "Достижения получают все, кто выполнил условие."]
        for kind, nomination in NOMINATIONS.items():
            if kind == "leader":
                text += ["", "В соревнованиях побеждают все, кто делит лучший результат выше нуля."]
            text += ["", f"{nomination.title} · +{nomination.xp} XP", nomination.rule]
        text += ["", "Итоги подводим 1-го числа в 01:00 МСК. Бонусы идут только в общий рейтинг."]
        keys = [[btn("Номинации месяца", "honors:month")]]
        if who.chat != self.db.int_val("owner"):
            keys.append(AWARDS_ROW)
        await self.send(who.chat, "\n".join(text), [*keys, HOME])

    async def personal_awards(self, who: Viewer, section: str, page: int | None) -> None:
        history = self.awards.history(who.id)
        total = sum(r.xp for r in history)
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
                if n := sum(r.kind == kind for r in history):
                    keys.append([btn(f"{nomination.title} ×{n}", f"awards:{kind}:0")])
            keys += [[btn("Номинации месяца", "honors:month")], rules, AWARDS_ROW, HOME]
        elif section in NOMINATIONS:
            nomination = NOMINATIONS[section]
            items = [r for r in history if r.kind == section]
            pages = chunks(items, HISTORY_PAGE)
            current = clamp_page(page, len(pages))
            text = [f"{nomination.title} ×{len(items)}", nomination.rule, ""]
            text += [f"{month_title(r.month)} · +{r.xp} XP" for r in (pages[current] if pages else [])]
            nav = arrows(current, len(pages), f"awards:{section}:", "Новее", "Раньше")
            keys = [*nav, [to_list], AWARDS_ROW, HOME]
        else:
            medals = self.db.medal_count(who.id)
            n = self.awards.interviews_total(who.id)
            month = self.quiz.local(who.id).month
            text = [
                "Мои награды",
                "",
                f"🎖 Медалей · {medals}",
                f"🏅 Номинаций · {len(history)}   |   +{total} XP",
                f"💼 Собеседований · {n}   |   +{n * INTERVIEW_XP} XP",
                f"За текущий месяц подтверждено · {self.awards.interviews(who.id, month)}",
                "",
                "Бонусы входят только в общий рейтинг.",
            ]
            keys = [[btn("🎖 Медали", f"shelf:{who.chat}:0"), to_list], rules, HOME]
        await self.send(who.chat, "\n".join(text), keys)

    # Часовой пояс и рассылка

    async def zone_menu(self, who: Viewer) -> None:
        today, prefs = self.quiz.local(who.id), self.quiz.prefs(who.id)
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
        await self.send(who.chat, text, [*keys, [toggle], HOME])

    async def _city(self, who: Viewer, x: str, _: str) -> None:
        i = to_int(x)
        await self.change_zone(who, CITIES[i][1] if i is not None and 0 <= i < len(CITIES) else None)

    async def change_zone(self, who: Viewer, raw: str | None) -> None:
        zone = russian_zone(raw)
        if not zone:
            return await self.zone_menu(who)
        later = self.quiz.set_zone(who.id, zone)
        text = (
            f"Выбран пояс {zone_name(zone)} · сейчас {calendar(self.quiz.now(), zone).time}. "
            + ("Изменение вступит в силу после полуночи по прежнему времени." if later else "Настройка сохранена.")
            + " Рассылка — в 10:00 по выбранному времени."
            + (" Сейчас рассылка отключена." if self.quiz.prefs(who.id).muted else "")
        )
        await self.send(who.chat, text, [ZONE_ROW, HOME])

    async def mute(self, who: Viewer, muted: bool) -> None:
        self.quiz.set_muted(who.id, muted)
        text = "Рассылка выключена. Вопросы доступны в профиле." if muted else "Рассылка включена."
        await self.send(who.chat, text, [ZONE_ROW, HOME])

    async def tick(self) -> None:
        """Подводит итоги месяца и рассылает вопросы тем, у кого наступило 10:00."""
        if self._ticking:
            return
        self._ticking = True
        try:
            self.awards.settle()
            for person in sorted(self.db.people(), key=lambda p: p.telegram_id):
                who = Viewer(person.telegram_id, person.id)
                if not self._due(who.id):
                    continue
                if not await self._deliver(who):
                    break
                await self.sleep(0.11)  # общий лимит Telegram — 30 сообщений в секунду
        finally:
            self._ticking = False

    def _due(self, person_id: UUID) -> bool:
        today, prefs = self.quiz.local(person_id), self.quiz.prefs(person_id)
        if not SEND_FROM <= today.time < SEND_UNTIL or prefs.muted:
            return False
        if (prefs.last_send or "") >= today.day or prefs.attempt > self.quiz.now():
            return False
        started = calendar(self.db.int_val("quiz_started"), today.zone)
        if started.day == today.day and started.time > SEND_FROM:
            return False
        last = self.quiz.last_daily(person_id)
        if last and last.period >= today.day:
            self._sent(person_id, today.day)
            return False
        return True

    def _sent(self, person_id: UUID, day: str) -> None:
        self.quiz.update_prefs(person_id, last_send=day, attempt=0, tries=0)

    async def _deliver(self, who: Viewer) -> bool:
        """Отправляет вопрос. False, если Telegram попросил всех подождать."""
        day = self.quiz.local(who.id).day
        try:
            await self.present(who, "day", auto=True)
        except TelegramError as e:
            prefs = self.quiz.prefs(who.id)  # за время отправки ученик мог сам отключить рассылку
            wait = e.retry_after or min(3600, 60 * 2 ** min(6, prefs.tries))
            self.quiz.update_prefs(
                who.id,
                attempt=self.quiz.now() + wait * 1000,
                tries=prefs.tries + 1,
                muted=BLOCKED if e.status == 403 else prefs.muted,
            )
            if e.retry_after:
                await self.sleep(e.retry_after)
                return False
        else:
            self._sent(who.id, day)
        return True
