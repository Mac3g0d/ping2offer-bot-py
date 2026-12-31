"""Вопросы дня и недельные блицы: выдача, проверка, серии, XP и время ученика."""

import json
import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from importlib.resources import files
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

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
from .models import BlitzSet, Milestone, Person, Preferences, Question, Thanks

type Kind = Literal["day", "week"]
type Bank = dict[str, list[list[str]]]

SECTIONS = ("1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "3.3", "4", "common")
BLITZ_SIZE = 5
BLITZ_XP = 5
DAILY_XP = 10
BLOCKED = 2  # см. Preferences.muted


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
        with self.db.tx() as s:
            for p in s.scalars(select(Preferences)):
                p.zone = migrate_zone(p.zone, ms)
                p.pending = migrate_zone(p.pending, ms) if p.pending else None
            self.db.set("zones_ru_v1", 1)

    # Время и настройки ученика

    def saved_prefs(self, person_id: UUID | None) -> Preferences | None:
        with self.db.tx() as s:
            return s.scalar(select(Preferences).where(Preferences.person_id == person_id))

    def prefs(self, person_id: UUID | None) -> Preferences:
        """Настройки или значения по умолчанию, если ученик их не менял."""
        return self.saved_prefs(person_id) or Preferences(zone=MOSCOW, muted=0, attempt=0, tries=0)

    def update_prefs(self, person_id: UUID, **values: Any) -> None:
        with self.db.tx() as s:
            if not s.get(Person, person_id):
                return  # ученика удалили, пока ему отправляли вопрос
            self.db.insert_new(Preferences, person_id=person_id)
            s.execute(update(Preferences).where(Preferences.person_id == person_id).values(**values))

    def local(self, person_id: UUID | None) -> Calendar:
        """Местное время ученика. Включает отложенную смену пояса, если её срок настал."""
        p, ms = self.prefs(person_id), self.now()
        current = calendar(ms, p.zone)
        if not p.pending or current.day <= p.until_day:
            return current
        effective = calendar(ms, p.pending)
        # При переходе на восток календарная дата может выпасть. Серия за неё не прерывается.
        bridge = None
        last = self.last_daily(person_id)
        if effective.day > shift(p.until_day, 1) and last and last.period == p.until_day:
            first = calendar(midnight_after(p.until_day, p.zone), p.pending)
            if first.day == effective.day:
                bridge = effective.day
        self.update_prefs(
            person_id, zone=p.pending, pending=None, until_day=None, attempt=0, tries=0, joined_day=bridge
        )
        return effective

    def set_zone(self, person_id: UUID, zone: str) -> bool:
        """Меняет пояс. True, если изменение отложено до полуночи по прежнему времени."""
        target = calendar(self.now(), zone)
        current = self.local(person_id)
        used = self.db.count(
            Question,
            Question.person_id == person_id,
            or_(Question.answered == current.day, and_(Question.kind == "day", Question.period == current.day)),
        )
        later = zone != current.zone and (used > 0 or current.day != target.day)
        if later:
            self.update_prefs(person_id, pending=zone, until_day=current.day)
        else:
            self.update_prefs(person_id, zone=zone, pending=None, until_day=None, attempt=0, tries=0)
        return later

    def set_muted(self, person_id: UUID, muted: bool) -> None:
        self.update_prefs(person_id, muted=int(muted), tries=0, attempt=0)

    def unblock(self, person_id: UUID) -> None:
        """Ученик снова пишет боту. Возвращает рассылку, если он не отключал её сам."""
        if self.prefs(person_id).muted == BLOCKED:
            self.set_muted(person_id, False)

    # Серии и XP

    def last_daily(self, person_id: UUID | None) -> Question | None:
        query = select(Question).where(
            Question.person_id == person_id, Question.kind == "day", Question.answered.is_not(None)
        )
        with self.db.tx() as s:
            return s.scalar(query.order_by(Question.period.desc()).limit(1))

    def streak(self, person_id: UUID, today: Calendar) -> int:
        last = self.last_daily(person_id)
        if last and (last.period >= shift(today.day, -1) or self.prefs(person_id).joined_day == today.day):
            return last.streak
        return 0

    def daily_totals(self, person_id: UUID) -> tuple[int, int, int]:
        """Ответов на вопросы дня, из них верных, рекорд серии."""
        query = select(func.count(), func.sum(Question.correct), func.max(Question.streak)).where(
            Question.person_id == person_id, Question.kind == "day", Question.answered.is_not(None)
        )
        with self.db.tx() as s:
            total, good, best = s.execute(query).one()
        return total, good or 0, best or 0

    def blitz(self, person_id: UUID, today: Calendar) -> Blitz:
        query = select(func.count(), func.sum(Question.correct), func.sum(Question.xp)).where(
            Question.person_id == person_id,
            Question.kind == "week",
            Question.period == today.week,
            Question.answered.is_not(None),
        )
        with self.db.tx() as s:
            n, correct, xp = s.execute(query).one()
        return Blitz(n, correct or 0, xp or 0)

    def mistake(self, person_id: UUID, n: int) -> tuple[int, Question | None]:
        """Число ошибок и n-я из них, начиная с последней."""
        wrong = (Question.person_id == person_id, Question.correct == 0)
        query = select(Question).where(*wrong).order_by(Question.answered.desc(), Question.id.desc())
        with self.db.tx() as s:
            return self.db.count(Question, *wrong), s.scalar(query.limit(1).offset(n))

    # Выдача вопросов

    def _pick_daily(self, session: Session, person_id: UUID, section: str) -> int:
        """Сначала новые вопросы, затем случайный из самой давней трети."""
        query = select(Question.number, func.max(Question.period)).where(
            Question.person_id == person_id, Question.kind == "day", Question.section == section
        )
        seen = dict(map(tuple, session.execute(query.group_by(Question.number))))
        pool = range(len(BANK[section]))
        if fresh := [i for i in pool if i not in seen]:
            return secrets.choice(fresh)
        oldest = sorted(pool, key=seen.__getitem__)
        return secrets.choice(oldest[: max(1, len(oldest) // 3)])

    def _weekly_set(self, session: Session, week: str) -> list[dict]:
        """Общие для группы вопросы недели. Набор сохраняется вместе с текстом."""
        if saved := session.scalar(select(BlitzSet).where(BlitzSet.week == week)):
            return saved.items
        earlier = select(BlitzSet).where(BlitzSet.week < week).order_by(BlitzSet.week.desc()).limit(5)
        recent = {item["index"] for blitz in session.scalars(earlier) for item in blitz.items}
        ids = range(len(BANK["common"]))
        fresh = shuffled([i for i in ids if i not in recent])
        order = fresh + shuffled([i for i in ids if i in recent])
        items = [{"index": i, "q": BANK["common"][i]} for i in order[:BLITZ_SIZE]]
        session.add(BlitzSet(week=week, items=items))
        return items

    def _daily_section(self, step: int, today: Calendar) -> str:
        section = self.db.course.code(step)
        if section in BANK:
            return section
        # На собеседованиях и после трудоустройства разделы чередуются по дням.
        rotation = [s for s in BANK if s not in ("common", "4")]
        return rotation[day_number(today.day) % len(rotation)]

    def issue(self, person_id: UUID, kind: Kind) -> Sequence[Question]:
        """Вопросы текущего периода. Повторный вызов возвращает те же самые."""
        today = self.local(person_id)
        weekly = kind == "week"
        period = today.week if weekly else today.day
        mine = (Question.person_id == person_id, Question.kind == kind)
        with self.db.tx() as s:
            person = s.get(Person, person_id)
            if not person or person.step < 0 or self.db.count(Question, *mine, Question.period > period):
                return []
            current = select(Question).where(*mine, Question.period == period).order_by(Question.slot)
            if existing := s.scalars(current).all():
                return existing
            if weekly:
                section, items = "common", self._weekly_set(s, period)
            else:
                section = self._daily_section(person.step, today)
                index = self._pick_daily(s, person_id, section)
                items = [{"index": index, "q": BANK[section][index]}]
            questions = []
            for slot, item in enumerate(items):
                prompt, correct, *wrong, note = item["q"]
                options = shuffled([correct, *wrong])
                body = {"prompt": prompt, "options": options, "key": options.index(correct), "note": note}
                questions.append(
                    Question(
                        person_id=person_id,
                        kind=kind,
                        period=period,
                        slot=slot,
                        section=section,
                        number=item["index"],
                        body=body,
                    )
                )
            s.add_all(questions)
            return questions

    def check(self, person_id: UUID, token: str, choice: int) -> tuple[Question, bool] | None:
        """Принимает ответ. Возвращает (вопрос, повтор) или None, если вопрос закрыт или чужой."""
        today = self.local(person_id)
        with self.db.tx() as s:
            question = s.scalar(select(Question).where(Question.person_id == person_id, Question.token == token))
            if not question or choice not in (0, 1, 2):
                return None
            daily = question.kind == "day"
            if question.period != (today.day if daily else today.week):
                return None
            if question.answered:
                return question, True
            if not daily and question.slot != self.blitz(person_id, today).n:
                return None
            right = question.body["key"] == choice
            question.streak = self.streak(person_id, today) + 1 if daily else 0
            question.xp = 0 if not right else DAILY_XP + bonus(question.streak) if daily else BLITZ_XP
            question.choice = choice
            question.correct = int(right)
            question.answered = today.day
            return question, False

    # События курса

    def thanks(self, actor: Person, message: dict) -> bool:
        """Благодарность ответом на сообщение: один раз в месяц для каждой пары."""
        reply = message.get("reply_to_message") or {}
        author = reply.get("from")
        if not author or author.get("is_bot") or author["id"] == actor.telegram_id:
            return False
        if reply.get("sender_chat") or message.get("sender_chat"):
            return False
        helper = self.db.person(author["id"])
        if actor.step < 0 or not helper or helper.step < 0:
            return False
        month = self.local(helper.id).month
        return self.db.insert_new(Thanks, actor_id=actor.id, helper_id=helper.id, month=month)

    def record(self, person_id: UUID, old: int, new: int, defense: bool) -> None:
        """Фиксирует защиты для номинаций. Ручная правка этапа защитой не считается."""
        course = self.db.course
        today = self.local(person_id)
        if old < 0:
            # После 10:00 рассылка начинается со следующего дня.
            self.update_prefs(person_id, last_send=today.day if today.time > "10:00" else None)
        events = []
        if defense and 0 <= old < course.interviews and new == old + 1:
            events += [f"pass-{old}", "first"]
        if new == course.employed and old >= 0:
            events.append("job")
        for event in events:
            self.db.insert_new(Milestone, person_id=person_id, event=event, day=today.day)
