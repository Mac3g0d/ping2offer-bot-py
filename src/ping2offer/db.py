"""База SQLite: схема, транзакции, перемещение по этапам, медали, карта группы.

Схема совместима с базой прежней версии бота на Node.js.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .course import Course
from .settings import ConfigError
from .text import russian_key, tg_len

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY, alias TEXT NOT NULL, step INTEGER NOT NULL DEFAULT -1,
  revision INTEGER NOT NULL DEFAULT 0, joined INTEGER DEFAULT(unixepoch()));
CREATE TABLE IF NOT EXISTS medals(id INTEGER PRIMARY KEY, topic TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
  task TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs(person INTEGER PRIMARY KEY REFERENCES people(id) ON DELETE CASCADE,
  title TEXT NOT NULL, visible INTEGER NOT NULL DEFAULT 0, token TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS earned(person INTEGER REFERENCES people ON DELETE CASCADE,
  medal INTEGER REFERENCES medals, at INTEGER DEFAULT(unixepoch()), PRIMARY KEY(person,medal));
CREATE TABLE IF NOT EXISTS events(person INTEGER REFERENCES people ON DELETE CASCADE,
  kind TEXT, detail TEXT, at INTEGER DEFAULT(unixepoch()));
CREATE TABLE IF NOT EXISTS badges(person INTEGER REFERENCES people ON DELETE CASCADE,
  title TEXT, PRIMARY KEY(person,title));
CREATE TABLE IF NOT EXISTS shares(person INTEGER, medal INTEGER, PRIMARY KEY(person,medal),
  FOREIGN KEY(person,medal) REFERENCES earned(person,medal) ON DELETE CASCADE);

-- muted: 0 рассылка включена, 1 отключена учеником, 2 ученик заблокировал бота
CREATE TABLE IF NOT EXISTS prefs(person INTEGER PRIMARY KEY REFERENCES people ON DELETE CASCADE,
  zone TEXT NOT NULL DEFAULT 'Europe/Moscow', pending TEXT, until_day TEXT, joined_day TEXT,
  muted INTEGER NOT NULL DEFAULT 0, last_send TEXT, attempt INTEGER DEFAULT 0, tries INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS quiz(person INTEGER REFERENCES people ON DELETE CASCADE,
  kind TEXT, period TEXT, slot INTEGER, section TEXT, question INTEGER, token TEXT UNIQUE, body TEXT,
  choice INTEGER, correct INTEGER, xp INTEGER, streak INTEGER, answered TEXT,
  PRIMARY KEY(person,kind,period,slot));
CREATE INDEX IF NOT EXISTS quiz_days ON quiz(answered,person);
CREATE TABLE IF NOT EXISTS blitz_sets(week TEXT PRIMARY KEY, items TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS gratitude(actor INTEGER REFERENCES people ON DELETE CASCADE,
  helper INTEGER REFERENCES people ON DELETE CASCADE, month TEXT, PRIMARY KEY(actor,helper,month));
CREATE TABLE IF NOT EXISTS milestones(person INTEGER REFERENCES people ON DELETE CASCADE,
  event TEXT, day TEXT, PRIMARY KEY(person,event));

CREATE TABLE IF NOT EXISTS interviews(person INTEGER REFERENCES people ON DELETE CASCADE,
  month TEXT NOT NULL, n INTEGER NOT NULL CHECK(n>=0), PRIMARY KEY(person,month));
CREATE TABLE IF NOT EXISTS nominations(person INTEGER REFERENCES people ON DELETE CASCADE,
  month TEXT NOT NULL, kind TEXT NOT NULL, xp INTEGER NOT NULL, PRIMARY KEY(person,month,kind));
CREATE INDEX IF NOT EXISTS nomination_month ON nominations(month);
CREATE TEMP VIEW IF NOT EXISTS earned_xp AS
  SELECT person, substr(answered,1,7) AS period, xp FROM quiz WHERE answered IS NOT NULL
  UNION ALL SELECT person, NULL, xp FROM nominations
  UNION ALL SELECT person, NULL, 20*n FROM interviews;
"""

BADGES = ((3, "🥉 Коллекционер"), (5, "🥈 Энтузиаст"), (10, "🥇 Эксперт"))
BOARD_LIMIT = 4000
BOARD_TITLE = "🌐 Путь сетевого инженера"


class Database:
    def __init__(self, path: Path | str, course: Course):
        self.course = course
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.conn = sqlite3.connect(path, timeout=5, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        try:
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.executescript(SCHEMA)
            self._sync_course()
        except BaseException:
            self.conn.close()
            raise

    def _sync_course(self) -> None:
        codes = ",".join(s.code for s in self.course.stages)
        with self.tx():
            saved = self.val("codes")
            if saved and saved != codes and self.get("SELECT 1 FROM people WHERE step>=0"):
                raise ConfigError("Для смены структуры спринтов после зачисления нужен перенос этапов.")
            self.set("codes", codes)
            for medal in self.course.medals:
                self.add_medal(*medal)

    def close(self) -> None:
        self.conn.close()

    def run(self, sql: str, *args: Any) -> int:
        """Выполняет запрос и возвращает число изменённых строк."""
        return self.conn.execute(sql, args).rowcount

    def get(self, sql: str, *args: Any) -> sqlite3.Row | None:
        return self.conn.execute(sql, args).fetchone()

    def all(self, sql: str, *args: Any) -> list[sqlite3.Row]:
        return self.conn.execute(sql, args).fetchall()

    def scalar(self, sql: str, *args: Any) -> Any:
        row = self.get(sql, *args)
        return row[0] if row else None

    @contextmanager
    def tx(self) -> Iterator[None]:
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")

    def backup(self, path: Path) -> None:
        target = sqlite3.connect(path)
        try:
            self.conn.backup(target)
        finally:
            target.close()

    # Настройки бота

    def val(self, key: str) -> str | None:
        return self.scalar("SELECT v FROM settings WHERE k=?", key)

    def int_val(self, key: str) -> int:
        return int(self.val(key) or 0)

    def set(self, key: str, value: Any) -> None:
        self.run("INSERT OR REPLACE INTO settings VALUES(?,?)", key, str(value))

    # Ученики

    def person(self, uid: int | None) -> sqlite3.Row | None:
        return self.get("SELECT * FROM people WHERE id=?", uid)

    def job(self, uid: int) -> sqlite3.Row | None:
        return self.get("SELECT * FROM jobs WHERE person=?", uid)

    def move(self, uid: int, revision: int | None, step: int | None) -> bool:
        """Меняет этап, если запись не изменилась с момента показа кнопки."""
        if step is None or not 0 <= step <= self.course.employed:
            return False
        with self.tx():
            changed = self.run(
                "UPDATE people SET step=?, revision=revision+1 WHERE id=? AND revision=? AND step<>?",
                step, uid, revision, step,
            )  # fmt: skip
            if not changed:
                return False
            if step != self.course.employed:
                self.run("DELETE FROM jobs WHERE person=?", uid)
            self.run("INSERT INTO events(person,kind,detail) VALUES(?,'stage',?)", uid, str(step))
            self.set("dirty", 1)
        return True

    # Медали

    def medal(self, mid: int | None) -> sqlite3.Row | None:
        return self.get("SELECT * FROM medals WHERE id=?", mid)

    def add_medal(self, topic: str, title: str, task: str) -> bool:
        return self.run("INSERT OR IGNORE INTO medals(topic,title,task) VALUES(?,?,?)", topic, title, task) > 0

    def award(self, uid: int, mid: int) -> bool:
        """Выдаёт медаль и знаки за размер коллекции. False, если уже выдана."""
        with self.tx():
            total = self.scalar("SELECT COUNT(*) FROM medals")
            added = self.run(
                "INSERT OR IGNORE INTO earned(person,medal) SELECT id,? FROM people "
                "WHERE id=? AND step>=0 AND EXISTS(SELECT 1 FROM medals WHERE id=?)",
                mid, uid, mid,
            )  # fmt: skip
            if not added:
                return False
            count = self.scalar("SELECT COUNT(*) FROM earned WHERE person=?", uid)
            for limit, title in (*BADGES, (total, "💎 Полная коллекция")):
                if count >= limit:
                    self.run("INSERT OR IGNORE INTO badges VALUES(?,?)", uid, title)
            self.run("INSERT INTO events(person,kind,detail) VALUES(?,'medal',?)", uid, str(mid))
        return True

    # Карта группы

    def group_names(self, step: int) -> list[str]:
        rows = self.all(
            "SELECT p.alias, j.title FROM people p LEFT JOIN jobs j ON j.person=p.id AND j.visible=1 WHERE p.step=?",
            step,
        )
        rows.sort(key=lambda r: russian_key(r["alias"]))
        with_jobs = step == self.course.employed
        return [r["alias"] + (f" — {r['title']}" if with_jobs and r["title"] else "") for r in rows]

    def board(self) -> str:
        course = self.course
        names = [self.group_names(step) for step in range(course.employed + 1)]
        rows = [BOARD_TITLE, ""]
        if alumni := names[course.employed]:
            rows += ["🎓 Alumni · Трудоустроены", *alumni, ""]
        if searching := names[course.interviews]:
            rows += ["💼 Собеседования", ", ".join(searching), ""]
        for n, sprint in enumerate(course.sprints, 1):
            rows.append(f"{'🟢🔵🟣🟠'[n - 1]} {n}. {sprint.name}")
            for step, stage in enumerate(course.stages):
                if stage.sprint != n:
                    continue
                if len(sprint.parts) > 1:
                    rows.append(f"{stage.code} · {stage.topic}")
                if names[step]:
                    rows.append("  ↳ " + ", ".join(names[step]))
            rows.append("")
        rows.append("🎖 Награды в личном профиле")
        full = "\n".join(rows)
        if tg_len(full) <= BOARD_LIMIT:
            return full
        counts = [f"{course.label(step)} — {len(group)}" for step, group in enumerate(names)]
        note = "Список по этапам доступен ученикам в личном чате с ботом."
        return "\n".join([BOARD_TITLE, "", *counts, "", note])
