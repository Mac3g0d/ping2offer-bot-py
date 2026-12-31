"""Номинации месяца и подтверждённые собеседования.

Итог месяца и начисленные за него XP — одни и те же строки. Количество собеседований меняет
только преподаватель и только пока месяц открыт.
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from sqlalchemy import Select, Subquery, and_, case, func, null, select, union_all
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from .clock import next_month
from .db import Database
from .models import Interview, Milestone, Nomination, Person, Question, Thanks

INTERVIEW_XP = 20


@dataclass(frozen=True)
class Rule:
    title: str
    xp: int
    rule: str
    contest: bool = False  # побеждают все, кто делит лучший результат


NOMINATIONS = {
    "first": Rule("🚀 Первая защита", 10, "Первая зачтённая защита за весь курс."),
    "streak": Rule("🔥 Стабильность", 10, "В этом месяце серия достигла 28 дней или продолжалась дольше."),
    "accuracy": Rule("🎯 Точность", 10, "От 90% верных ответов на вопросы дня при участии хотя бы 15 дней за месяц."),
    "blitz": Rule("⚡ Эксперт блица", 10, "Завершить за месяц хотя бы 4 блица с результатом 5/5."),
    "leader": Rule("🏆 Лидер месяца", 10, "Больше всего XP за вопросы дня и блицы.", True),
    "progress": Rule("📈 Прогресс месяца", 10, "Больше всего зачтённых защит за месяц.", True),
    "help": Rule("🤝 Вклад в сообщество", 50, "Больше всего благодарностей от разных учеников за месяц.", True),
    "interviews": Rule(
        "💼 Собеседования",
        100,
        "Больше всего подтверждённых собеседований за месяц. "
        "Каждый участник также получает 20 XP за каждое подтверждённое собеседование.",
        True,
    ),
}


@dataclass(frozen=True)
class Winner:
    person_id: UUID
    kind: str
    xp: int
    alias: str = ""


@dataclass(frozen=True)
class Points:
    total: int
    monthly: int


@dataclass(frozen=True)
class Score:
    person_id: UUID
    alias: str
    xp: int


def earned_xp() -> Subquery:
    """Все начисления. Месяц есть только у ответов: бонусы идут в общий рейтинг."""
    return union_all(
        select(Question.person_id, func.substr(Question.answered, 1, 7).label("period"), Question.xp).where(
            Question.answered.is_not(None)
        ),
        select(Nomination.person_id, null(), Nomination.xp),
        select(Interview.person_id, null(), Interview.n * INTERVIEW_XP),
    ).subquery()


class Awards:
    def __init__(self, db: Database, open_month: Callable[[], str]):
        self.db = db
        self.open_month = open_month
        if not db.val("awards_from"):
            db.set("awards_from", open_month())
        self.start: str = db.val("awards_from")
        self.settle()

    @property
    def cursor(self) -> str:
        """Первый месяц, итоги которого ещё не подведены."""
        return self.db.val("awards_cursor") or self.start

    def _calculate(self, session: Session, month: str) -> list[Winner]:
        winners: list[Winner] = []
        answered = Question.answered.startswith(month + "-")
        achieved = Milestone.day.startswith(month + "-")

        def add(kind: str, people: Iterable[UUID]) -> None:
            winners.extend(Winner(person, kind, NOMINATIONS[kind].xp) for person in people)

        def best(kind: str, query: Select[tuple[UUID, int]]) -> None:
            rows = session.execute(query).all()
            top = max((n for _, n in rows), default=0)
            add(kind, (person for person, n in rows if n == top > 0))

        add("first", session.scalars(select(Milestone.person_id).where(Milestone.event == "first", achieved)))
        daily = select(Question.person_id).where(Question.kind == "day", answered).group_by(Question.person_id)
        add("streak", session.scalars(daily.having(func.max(Question.streak) >= 28)))
        accurate = and_(func.count() >= 15, func.sum(Question.correct) * 10 >= func.count() * 9)
        add("accuracy", session.scalars(daily.having(accurate)))
        # Неделя на стыке месяцев относится к месяцу пятого ответа.
        perfect = (
            select(Question.person_id)
            .where(Question.kind == "week", Question.answered.is_not(None))
            .group_by(Question.person_id, Question.period)
            .having(
                func.count() == 5,
                func.sum(Question.correct) == 5,
                func.max(Question.answered).startswith(month + "-"),
            )
            .subquery()
        )
        add(
            "blitz",
            session.scalars(select(perfect.c.person_id).group_by(perfect.c.person_id).having(func.count() >= 4)),
        )
        best("interviews", select(Interview.person_id, Interview.n).where(Interview.month == month))
        best(
            "leader",
            select(Question.person_id, func.sum(Question.xp)).where(answered).group_by(Question.person_id),
        )
        best(
            "progress",
            select(Milestone.person_id, func.count())
            .where(Milestone.event.startswith("pass-"), achieved)
            .group_by(Milestone.person_id),
        )
        best(
            "help",
            select(Thanks.helper_id, func.count()).where(Thanks.month == month).group_by(Thanks.helper_id),
        )
        return winners

    def settle(self) -> None:
        """Подводит итоги всех закончившихся месяцев, в том числе пропущенных из-за простоя."""
        end = self.open_month()
        with self.db.tx() as s:
            month = self.cursor
            if month >= end:
                return
            while month < end:
                for w in self._calculate(s, month):
                    self.db.insert_new(Nomination, person_id=w.person_id, month=month, kind=w.kind, xp=w.xp)
                month = next_month(month)
            self.db.set("awards_cursor", month)

    def results(self, month: str) -> tuple[bool, list[Winner]]:
        """Закрыт ли месяц и список победителей: итоговый или предварительный."""
        self.settle()
        closed = month < self.cursor
        with self.db.tx() as s:
            if closed:
                rows = s.scalars(select(Nomination).where(Nomination.month == month))
                winners = [Winner(r.person_id, r.kind, r.xp) for r in rows]
            else:
                winners = self._calculate(s, month)
        people = {p.id: p.alias for p in self.db.people()}
        return closed, [replace(w, alias=people[w.person_id]) for w in winners if w.person_id in people]

    def history(self, person_id: UUID) -> Sequence[Nomination]:
        self.settle()
        with self.db.tx() as s:
            return s.scalars(
                select(Nomination)
                .where(Nomination.person_id == person_id)
                .order_by(Nomination.month.desc(), Nomination.kind)
            ).all()

    def count(self, person_id: UUID) -> int:
        self.settle()
        return self.db.count(Nomination, Nomination.person_id == person_id)

    def interviews(self, person_id: UUID, month: str) -> int:
        with self.db.tx() as s:
            query = select(Interview.n).where(Interview.person_id == person_id, Interview.month == month)
            return s.scalar(query) or 0

    def interviews_total(self, person_id: UUID) -> int:
        with self.db.tx() as s:
            return s.scalar(select(func.sum(Interview.n)).where(Interview.person_id == person_id)) or 0

    def confirm(self, person_id: UUID, month: str, n: int) -> bool:
        if month < self.open_month() or month < self.cursor or n < 0:
            return False
        with self.db.tx() as s:
            query = insert(Interview).values(person_id=person_id, month=month, n=n)
            s.execute(query.on_conflict_do_update(index_elements=["person_id", "month"], set_={"n": n}))
        return True

    # XP

    def points(self, person_id: UUID, month: str) -> Points:
        self.settle()
        xp = earned_xp()
        monthly = func.sum(case((xp.c.period == month, xp.c.xp), else_=0))
        with self.db.tx() as s:
            total, this_month = s.execute(select(func.sum(xp.c.xp), monthly).where(xp.c.person_id == person_id)).one()
        return Points(total or 0, this_month or 0)

    def scores(self, month: str | None) -> list[Score]:
        """Рейтинг за месяц или за всё время, только с ненулевым результатом."""
        self.settle()
        xp = earned_xp()
        total = func.sum(xp.c.xp)
        query = (
            select(Person.id, Person.alias, total)
            .join(xp, xp.c.person_id == Person.id)
            .where(Person.step >= 0)
            .group_by(Person.id)
            .having(total > 0)
            .order_by(total.desc(), Person.alias)
        )
        if month:
            query = query.where(xp.c.period == month)
        with self.db.tx() as s:
            return [Score(*row) for row in s.execute(query)]
