"""Вопросы дня и недельные блицы: выдача, проверка, серии, XP и время ученика."""

import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from importlib.resources import files
from typing import Literal
from uuid import uuid4

from .awards import Awards
from .clock import (
    KALININGRAD,
    MOSCOW,
    Calendar,
    calendar,
    day_number,
    midnight_after,
    migrate_zone,
    now_ms,
    shift,
)
from .db import Database

type Kind = Literal["day", "week"]
type Bank = dict[str, list[list[str]]]

SECTIONS = ("1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "3.3", "4", "common")
BLITZ_SIZE = 5
BLITZ_XP = 5
DAILY_XP = 10
BLOCKED = 2  # см. столбец prefs.muted


def load_bank() -> Bank:
    """Каждый вопрос: текст, верный ответ, два неверных, пояснение."""
    bank = json.loads(files(__package__).joinpath("questions.json").read_text(encoding="utf-8"))
    for section in SECTIONS:
        rows = bank.get(section, [])
        broken = any(len(r) != 5 or not all(v.strip() for v in r) or len(set(r[1:4])) != 3 for r in rows)
        if len(rows) < BLITZ_SIZE or broken:
            raise ValueError(f"Проверь вопросы {section}")
    return bank


BANK = load_bank()


def bonus(streak: int) -> int:
    """Прибавка к XP за день серии. Цикл длится 30 дней."""
    if streak <= 0:
        return 0
    day = cycle_day(streak)
    return 0 if day <= 2 else 5 if day <= 10 else 10 if day <= 20 else 15


def cycle_day(streak: int) -> int:
    return (streak - 1) % 30 + 1


def shuffled[T](items: list[T]) -> list[T]:
    out = list(items)
    for i in range(len(out) - 1, 0, -1):
        j = secrets.randbelow(i + 1)
        out[i], out[j] = out[j], out[i]
    return out


@dataclass(frozen=True)
class Prefs:
    zone: str = MOSCOW
    pending: str | None = None  # пояс, который включится после until_day
    until_day: str | None = None
    joined_day: str | None = None  # день после пропущенной при смене пояса даты, серия сохраняется
    muted: int = 0
    last_send: str | None = None
    attempt: int = 0
    tries: int = 0
    saved: bool = False


@dataclass(frozen=True)
class Points:
    total: int
    monthly: int


@dataclass(frozen=True)
class Blitz:
    n: int
    correct: int
    xp: int

    @property
    def done(self) -> bool:
        return self.n >= BLITZ_SIZE


class Quiz:
    def __init__(self, db: Database, now: Callable[[], int] = now_ms):
        self.db = db
        self.now = now
        # Первая установка не должна вызвать запоздалую массовую рассылку.
        if not db.val("quiz_started"):
            db.set("quiz_started", now())
        self._migrate_zones()
        self.awards = Awards(db, lambda: calendar(now(), KALININGRAD).month)

    def _migrate_zones(self) -> None:
        if self.db.val("zones_ru_v1"):
            return
        ms = self.now()
        with self.db.tx():
            for p in self.db.all("SELECT person,zone,pending FROM prefs"):
                pending = migrate_zone(p["pending"], ms) if p["pending"] else None
                self.db.run(
                    "UPDATE prefs SET zone=?,pending=? WHERE person=?",
                    migrate_zone(p["zone"], ms), pending, p["person"],
                )  # fmt: skip
            self.db.set("zones_ru_v1", 1)

    # Время и настройки ученика

    def prefs(self, uid: int) -> Prefs:
        row = self.db.get("SELECT * FROM prefs WHERE person=?", uid)
        if not row:
            return Prefs()
        values = {k: row[k] for k in row.keys() if k != "person"}  # noqa: SIM118
        return Prefs(**{**values, "attempt": row["attempt"] or 0, "tries": row["tries"] or 0}, saved=True)

    def ensure_prefs(self, uid: int) -> None:
        self.db.run("INSERT OR IGNORE INTO prefs(person) VALUES(?)", uid)

    def local(self, uid: int) -> Calendar:
        """Местное время ученика. Включает отложенную смену пояса, если её срок настал."""
        p, ms = self.prefs(uid), self.now()
        current = calendar(ms, p.zone)
        if not p.pending or current.day <= p.until_day:
            return current
        effective = calendar(ms, p.pending)
        # При переходе на восток календарная дата может выпасть. Серия за неё не прерывается.
        bridge = None
        last = self.last_daily(uid)
        if effective.day > shift(p.until_day, 1) and last and last["period"] == p.until_day:
            first = calendar(midnight_after(p.until_day, p.zone), p.pending)
            if first.day == effective.day:
                bridge = effective.day
        self.db.run(
            "UPDATE prefs SET zone=pending,pending=NULL,until_day=NULL,attempt=0,tries=0,joined_day=? "
            "WHERE person=?",
            bridge, uid,
        )  # fmt: skip
        return effective

    def set_zone(self, uid: int, zone: str) -> bool:
        """Меняет пояс. True, если изменение отложено до полуночи по прежнему времени."""
        target = calendar(self.now(), zone)
        current = self.local(uid)
        self.ensure_prefs(uid)
        used = self.db.get(
            "SELECT 1 FROM quiz WHERE person=? AND (answered=? OR (kind='day' AND period=?))",
            uid, current.day, current.day,
        )  # fmt: skip
        later = zone != current.zone and (used is not None or current.day != target.day)
        if later:
            self.db.run("UPDATE prefs SET pending=?,until_day=? WHERE person=?", zone, current.day, uid)
        else:
            self.db.run(
                "UPDATE prefs SET zone=?,pending=NULL,until_day=NULL,attempt=0,tries=0 WHERE person=?",
                zone,
                uid,
            )
        return later

    def set_muted(self, uid: int, muted: bool) -> None:
        self.ensure_prefs(uid)
        self.db.run("UPDATE prefs SET muted=?,tries=0,attempt=0 WHERE person=?", int(muted), uid)

    def unblock(self, uid: int) -> None:
        """Ученик снова пишет боту. Возвращает рассылку, если он не отключал её сам."""
        self.db.run("UPDATE prefs SET muted=0,tries=0,attempt=0 WHERE person=? AND muted=?", uid, BLOCKED)

    # Серии и XP

    def last_daily(self, uid: int):
        return self.db.get(
            "SELECT * FROM quiz WHERE person=? AND kind='day' AND answered IS NOT NULL ORDER BY period DESC LIMIT 1",
            uid,
        )

    def streak(self, uid: int, today: Calendar) -> int:
        last = self.last_daily(uid)
        if last and (last["period"] >= shift(today.day, -1) or self.prefs(uid).joined_day == today.day):
            return last["streak"]
        return 0

    def points(self, uid: int, today: Calendar) -> Points:
        self.awards.settle()
        row = self.db.get(
            "SELECT coalesce(sum(xp),0), coalesce(sum(CASE WHEN period=? THEN xp ELSE 0 END),0) "
            "FROM earned_xp WHERE person=?",
            today.month, uid,
        )  # fmt: skip
        return Points(*row)

    def blitz(self, uid: int, today: Calendar) -> Blitz:
        row = self.db.get(
            "SELECT count(*), coalesce(sum(correct),0), coalesce(sum(xp),0) FROM quiz "
            "WHERE person=? AND kind='week' AND period=? AND answered IS NOT NULL",
            uid, today.week,
        )  # fmt: skip
        return Blitz(*row)

    # Выдача вопросов

    def _pick_daily(self, uid: int, section: str) -> int:
        """Сначала новые вопросы, затем случайный из самой давней трети."""
        seen = {
            r["question"]: r["recent"]
            for r in self.db.all(
                "SELECT question,max(period) AS recent FROM quiz "
                "WHERE person=? AND kind='day' AND section=? GROUP BY question",
                uid, section,
            )
        }  # fmt: skip
        pool = range(len(BANK[section]))
        if fresh := [i for i in pool if i not in seen]:
            return secrets.choice(fresh)
        oldest = sorted(pool, key=seen.__getitem__)
        return secrets.choice(oldest[: max(1, len(oldest) // 3)])

    def _weekly_set(self, week: str) -> list[dict]:
        """Общие для группы вопросы недели. Набор сохраняется вместе с текстом."""
        if saved := self.db.scalar("SELECT items FROM blitz_sets WHERE week=?", week):
            return json.loads(saved)
        recent = {
            item["index"]
            for r in self.db.all("SELECT items FROM blitz_sets WHERE week<? ORDER BY week DESC LIMIT 5", week)
            for item in json.loads(r["items"])
        }
        ids = range(len(BANK["common"]))
        fresh = shuffled([i for i in ids if i not in recent])
        order = fresh + shuffled([i for i in ids if i in recent])
        items = [{"index": i, "q": BANK["common"][i]} for i in order[:BLITZ_SIZE]]
        self.db.run("INSERT INTO blitz_sets VALUES(?,?)", week, json.dumps(items, ensure_ascii=False))
        return items

    def _daily_section(self, step: int, today: Calendar) -> str:
        section = self.db.course.code(step)
        if section in BANK:
            return section
        # На собеседованиях и после трудоустройства разделы чередуются по дням.
        rotation = [s for s in BANK if s not in ("common", "4")]
        return rotation[day_number(today.day) % len(rotation)]

    def issue(self, uid: int, kind: Kind) -> list:
        """Вопросы текущего периода. Повторный вызов возвращает те же самые."""
        today = self.local(uid)
        weekly = kind == "week"
        period = today.week if weekly else today.day
        rows_sql = "SELECT * FROM quiz WHERE person=? AND kind=? AND period=? ORDER BY slot"
        with self.db.tx():
            pupil = self.db.get("SELECT step FROM people WHERE id=? AND step>=0", uid)
            if not pupil:
                return []
            if self.db.get("SELECT 1 FROM quiz WHERE person=? AND kind=? AND period>?", uid, kind, period):
                return []
            if existing := self.db.all(rows_sql, uid, kind, period):
                return existing
            if weekly:
                section, items = "common", self._weekly_set(period)
            else:
                section = self._daily_section(pupil["step"], today)
                index = self._pick_daily(uid, section)
                items = [{"index": index, "q": BANK[section][index]}]
            for slot, item in enumerate(items):
                prompt, correct, *wrong, note = item["q"]
                options = shuffled([correct, *wrong])
                body = {"prompt": prompt, "options": options, "key": options.index(correct), "note": note}
                self.db.run(
                    "INSERT INTO quiz(person,kind,period,slot,section,question,token,body) VALUES(?,?,?,?,?,?,?,?)",
                    uid, kind, period, slot, section, item["index"], str(uuid4()),
                    json.dumps(body, ensure_ascii=False),
                )  # fmt: skip
            return self.db.all(rows_sql, uid, kind, period)

    def check(self, uid: int, token: str, choice: int):
        """Принимает ответ. Возвращает (строка, повтор) или None, если вопрос закрыт или чужой."""
        today = self.local(uid)
        find = "SELECT * FROM quiz WHERE person=? AND token=?"
        with self.db.tx():
            row = self.db.get(find, uid, token)
            if not row or choice not in (0, 1, 2):
                return None
            daily = row["kind"] == "day"
            if row["period"] != (today.day if daily else today.week):
                return None
            if row["answered"]:
                return row, True
            if not daily and row["slot"] != self.blitz(uid, today).n:
                return None
            right = json.loads(row["body"])["key"] == choice
            streak = self.streak(uid, today) + 1 if daily else 0
            xp = 0 if not right else DAILY_XP + bonus(streak) if daily else BLITZ_XP
            self.db.run(
                "UPDATE quiz SET choice=?,correct=?,xp=?,streak=?,answered=? WHERE person=? AND token=?",
                choice, int(right), xp, streak, today.day, uid, token,
            )  # fmt: skip
            return self.db.get(find, uid, token), False

    # События курса

    def thanks(self, actor: int, message: dict) -> bool:
        """Благодарность ответом на сообщение: один раз в месяц для каждой пары."""
        reply = message.get("reply_to_message") or {}
        helper = reply.get("from")
        if not helper or helper.get("is_bot") or helper["id"] == actor:
            return False
        if reply.get("sender_chat") or message.get("sender_chat"):
            return False
        both = self.db.scalar("SELECT count(*) FROM people WHERE step>=0 AND id IN (?,?)", actor, helper["id"])
        if both != 2:
            return False
        month = self.local(helper["id"]).month
        return self.db.run("INSERT OR IGNORE INTO gratitude VALUES(?,?,?)", actor, helper["id"], month) > 0

    def record(self, uid: int, old: int, new: int, defense: bool) -> None:
        """Фиксирует защиты для номинаций. Ручная правка этапа защитой не считается."""
        course = self.db.course
        if old < 0:
            self.ensure_prefs(uid)
            today = self.local(uid)
            if today.time > "10:00":
                self.db.run("UPDATE prefs SET last_send=? WHERE person=?", today.day, uid)
        events = []
        if defense and 0 <= old < course.interviews and new == old + 1:
            events += [f"pass-{old}", "first"]
        if new == course.employed and old >= 0:
            events.append("job")
        for event in events:
            self.db.run("INSERT OR IGNORE INTO milestones VALUES(?,?,?)", uid, event, self.local(uid).day)
