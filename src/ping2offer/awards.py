"""Номинации месяца и подтверждённые собеседования.

Итог месяца и начисленные за него XP — одни и те же строки. Количество собеседований меняет
только преподаватель и только пока месяц открыт.
"""

from collections.abc import Callable
from dataclasses import dataclass

from .clock import next_month
from .db import Database

INTERVIEW_XP = 20


@dataclass(frozen=True)
class Nomination:
    title: str
    xp: int
    rule: str
    contest: bool = False  # побеждают все, кто делит лучший результат


NOMINATIONS = {
    "first": Nomination("🚀 Первая защита", 10, "Первая зачтённая защита за весь курс."),
    "streak": Nomination("🔥 Стабильность", 10, "В этом месяце серия достигла 28 дней или продолжалась дольше."),
    "accuracy": Nomination(
        "🎯 Точность", 10, "От 90% верных ответов на вопросы дня при участии хотя бы 15 дней за месяц."
    ),
    "blitz": Nomination("⚡ Эксперт блица", 10, "Завершить за месяц хотя бы 4 блица с результатом 5/5."),
    "leader": Nomination("🏆 Лидер месяца", 10, "Больше всего XP за вопросы дня и блицы.", True),
    "progress": Nomination("📈 Прогресс месяца", 10, "Больше всего зачтённых защит за месяц.", True),
    "help": Nomination("🤝 Вклад в сообщество", 50, "Больше всего благодарностей от разных учеников за месяц.", True),
    "interviews": Nomination(
        "💼 Собеседования",
        100,
        "Больше всего подтверждённых собеседований за месяц. "
        "Каждый участник также получает 20 XP за каждое подтверждённое собеседование.",
        True,
    ),
}


@dataclass(frozen=True)
class Winner:
    person: int
    kind: str
    xp: int
    alias: str = ""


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

    def _calculate(self, month: str) -> list[Winner]:
        db, days = self.db, month + "-%"
        winners: list[Winner] = []

        def add(person: int, kind: str) -> None:
            winners.append(Winner(person, kind, NOMINATIONS[kind].xp))

        def best(kind: str, sql: str, arg: str) -> None:
            rows = db.all(sql, arg)
            top = max((r["n"] for r in rows), default=0)
            for r in rows:
                if top > 0 and r["n"] == top:
                    add(r["person"], kind)

        for r in db.all("SELECT person FROM milestones WHERE event='first' AND day LIKE ?", days):
            add(r["person"], "first")
        for r in db.all(
            "SELECT person, count(*) AS n, sum(correct) AS good, max(streak) AS chain "
            "FROM quiz WHERE kind='day' AND answered LIKE ? GROUP BY person",
            days,
        ):
            if r["chain"] >= 28:
                add(r["person"], "streak")
            if r["n"] >= 15 and r["good"] * 10 >= r["n"] * 9:
                add(r["person"], "accuracy")
        # Неделя на стыке месяцев относится к месяцу пятого ответа.
        for r in db.all(
            "SELECT person FROM (SELECT person,period FROM quiz WHERE kind='week' AND answered IS NOT NULL "
            "GROUP BY person,period HAVING count(*)=5 AND sum(correct)=5 AND max(answered) LIKE ?) "
            "GROUP BY person HAVING count(*)>=4",
            days,
        ):
            add(r["person"], "blitz")
        best("interviews", "SELECT person,n FROM interviews WHERE month=?", month)
        best("leader", "SELECT person,sum(xp) AS n FROM quiz WHERE answered LIKE ? GROUP BY person", days)
        best(
            "progress",
            "SELECT person,count(*) AS n FROM milestones WHERE event LIKE 'pass-%' AND day LIKE ? GROUP BY person",
            days,
        )
        best(
            "help",
            "SELECT helper AS person,count(*) AS n FROM gratitude WHERE month=? GROUP BY helper",
            month,
        )
        return winners

    def settle(self) -> None:
        """Подводит итоги всех закончившихся месяцев, в том числе пропущенных из-за простоя."""
        end = self.open_month()
        if self.cursor >= end:
            return
        with self.db.tx():
            month = self.cursor
            while month < end:
                for w in self._calculate(month):
                    self.db.run(
                        "INSERT OR IGNORE INTO nominations(person,month,kind,xp) VALUES(?,?,?,?)",
                        w.person, month, w.kind, w.xp,
                    )  # fmt: skip
                month = next_month(month)
            self.db.set("awards_cursor", month)

    def results(self, month: str) -> tuple[bool, list[Winner]]:
        """Закрыт ли месяц и список победителей: итоговый или предварительный."""
        self.settle()
        closed = month < self.cursor
        if closed:
            rows = self.db.all("SELECT person,kind,xp FROM nominations WHERE month=?", month)
            winners = [Winner(*r) for r in rows]
        else:
            winners = self._calculate(month)
        people = {r["id"]: r["alias"] for r in self.db.all("SELECT id,alias FROM people WHERE step>=0")}
        return closed, [Winner(w.person, w.kind, w.xp, people[w.person]) for w in winners if w.person in people]

    def history(self, uid: int) -> list:
        self.settle()
        return self.db.all("SELECT month,kind,xp FROM nominations WHERE person=? ORDER BY month DESC,kind", uid)

    def count(self, uid: int) -> int:
        self.settle()
        return self.db.scalar("SELECT count(*) FROM nominations WHERE person=?", uid)

    def interviews(self, uid: int, month: str) -> int:
        return self.db.scalar("SELECT n FROM interviews WHERE person=? AND month=?", uid, month) or 0

    def confirm(self, uid: int, month: str, n: int) -> bool:
        if month < self.open_month() or month < self.cursor or n < 0:
            return False
        self.db.run(
            "INSERT INTO interviews(person,month,n) VALUES(?,?,?) "
            "ON CONFLICT(person,month) DO UPDATE SET n=excluded.n",
            uid, month, n,
        )  # fmt: skip
        return True
