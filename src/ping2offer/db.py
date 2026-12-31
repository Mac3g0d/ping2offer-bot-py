"""Доступ к базе: транзакции, настройки, этапы, медали, карта группы."""

import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from advanced_alchemy.base import AdvancedDeclarativeBase
from sqlalchemy import Engine, and_, create_engine, delete, event, func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from .course import PENDING, Course
from .models import Badge, EarnedMedal, Event, Job, Medal, Person, Setting
from .settings import ConfigError
from .text import russian_key, tg_len

BADGES = ((3, "🥉 Коллекционер"), (5, "🥈 Энтузиаст"), (10, "🥇 Эксперт"))
BOARD_LIMIT = 4000
BOARD_TITLE = "🌐 Путь сетевого инженера"


def make_engine(path: Path | None = None) -> Engine:
    """Движок SQLite. Без пути — база в памяти."""
    if path:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    engine = create_engine(
        f"sqlite:///{path or ':memory:'}",
        connect_args={"timeout": 5},
        json_serializer=partial(json.dumps, ensure_ascii=False),
    )

    @event.listens_for(engine, "connect")
    def on_connect(connection: sqlite3.Connection, _: Any) -> None:
        connection.isolation_level = None  # транзакциями управляет SQLAlchemy, а не драйвер
        connection.execute("PRAGMA foreign_keys=ON")

    @event.listens_for(engine, "begin")
    def on_begin(connection: Any) -> None:
        # Сразу берём блокировку записи: рядом могут работать команды pair и backup.
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


def copy_database(engine: Engine, path: Path) -> None:
    """Согласованный снимок работающей базы."""
    path.touch(mode=0o600, exist_ok=False)
    source, target = engine.raw_connection(), sqlite3.connect(path)
    try:
        source.driver_connection.backup(target)
    finally:
        target.close()
        source.close()


class Database:
    def __init__(self, engine: Engine, course: Course):
        self.engine = engine
        self.course = course
        self._sessions = sessionmaker(engine, expire_on_commit=False)
        self._active: Session | None = None
        self._sync_course()

    def _sync_course(self) -> None:
        codes = ",".join(s.code for s in self.course.stages)
        with self.tx() as s:
            saved = self.val("codes")
            if saved and saved != codes and s.scalar(select(Person.id).where(Person.step >= 0).limit(1)):
                raise ConfigError("Для смены структуры спринтов после зачисления нужен перенос этапов.")
            self.set("codes", codes)
            for medal in self.course.medals:
                self.add_medal(*medal)

    def close(self) -> None:
        self.engine.dispose()

    @contextmanager
    def tx(self) -> Iterator[Session]:
        """Транзакция. Вложенный вызов присоединяется к внешней.

        Внутри нельзя вызывать await: другая задача попала бы в чужую транзакцию.
        Объекты после выхода остаются снимками, их можно читать, но не менять.
        """
        if self._active:
            yield self._active
            return
        with self._sessions.begin() as session:
            self._active = session
            try:
                yield session
            finally:
                self._active = None

    def insert_new(self, model: type[AdvancedDeclarativeBase], **values: Any) -> bool:
        """Добавляет запись. False, если такая уже есть."""
        with self.tx() as s:
            return s.execute(insert(model).values(**values).on_conflict_do_nothing()).rowcount > 0

    # Настройки бота

    def val(self, key: str) -> str | None:
        with self.tx() as s:
            return s.scalar(select(Setting.value).where(Setting.key == key))

    def int_val(self, key: str) -> int:
        return int(self.val(key) or 0)

    def set(self, key: str, value: Any) -> None:
        with self.tx() as s:
            query = insert(Setting).values(key=key, value=str(value))
            s.execute(query.on_conflict_do_update(index_elements=["key"], set_={"value": query.excluded.value}))

    # Ученики

    def person(self, telegram_id: int | None) -> Person | None:
        with self.tx() as s:
            return s.scalar(select(Person).where(Person.telegram_id == telegram_id))

    def people(self, pending: bool = False) -> Sequence[Person]:
        condition = Person.step == PENDING if pending else Person.step >= 0
        with self.tx() as s:
            return s.scalars(select(Person).where(condition).order_by(Person.alias)).all()

    def other_aliases(self, telegram_id: int) -> Sequence[str]:
        with self.tx() as s:
            return s.scalars(select(Person.alias).where(Person.telegram_id != telegram_id)).all()

    def apply(self, telegram_id: int, alias: str) -> None:
        with self.tx() as s:
            s.add(Person(telegram_id=telegram_id, alias=alias))

    def rename(self, person: Person, alias: str) -> None:
        with self.tx() as s:
            s.execute(update(Person).where(Person.id == person.id).values(alias=alias, revision=Person.revision + 1))
            if person.step >= 0:
                self.set("dirty", 1)

    def remove(self, person: Person) -> None:
        with self.tx() as s:
            s.execute(delete(Person).where(Person.id == person.id))

    def move(self, person_id: UUID, revision: int | None, step: int | None) -> bool:
        """Меняет этап, если запись не изменилась с момента показа кнопки."""
        if step is None or not 0 <= step <= self.course.employed:
            return False
        with self.tx() as s:
            changed = s.execute(
                update(Person)
                .where(Person.id == person_id, Person.revision == revision, Person.step != step)
                .values(step=step, revision=Person.revision + 1)
            ).rowcount
            if not changed:
                return False
            if step != self.course.employed:
                s.execute(delete(Job).where(Job.person_id == person_id))
            s.add(Event(person_id=person_id, kind="stage", detail=str(step)))
            self.set("dirty", 1)
        return True

    # Должности

    def job(self, person_id: UUID) -> Job | None:
        with self.tx() as s:
            return s.scalar(select(Job).where(Job.person_id == person_id))

    def set_job(self, person_id: UUID, title: str | None) -> bool:
        """Заменяет или удаляет должность. Новая всегда скрыта. True, если изменилась карта группы."""
        before = self.job(person_id)
        was_visible = before is not None and before.visible
        with self.tx() as s:
            s.execute(delete(Job).where(Job.person_id == person_id))
            if title is not None:
                s.add(Job(person_id=person_id, title=title))
            s.execute(update(Person).where(Person.id == person_id).values(revision=Person.revision + 1))
            if was_visible:
                self.set("dirty", 1)
        return was_visible

    def show_job(self, job: Job, visible: bool) -> None:
        with self.tx() as s:
            s.execute(update(Job).where(Job.id == job.id).values(visible=visible, token=str(uuid4())))
            self.set("dirty", 1)

    def detach_group(self) -> None:
        with self.tx() as s:
            self.set("group", "")
            self.set("post", "")
            # Согласие на показ должности относилось к отключённой группе.
            for job in s.scalars(select(Job)):
                job.visible = False
                job.token = str(uuid4())

    # Медали

    def medal(self, medal_id: UUID | None) -> Medal | None:
        with self.tx() as s:
            return s.get(Medal, medal_id) if medal_id else None

    def add_medal(self, topic: str, title: str, task: str) -> bool:
        return self.insert_new(Medal, topic=topic, title=title, task=task)

    def collection(self, person_id: UUID | None) -> list[tuple[Medal, EarnedMedal | None]]:
        """Весь каталог с отметками о получении."""
        owned = and_(EarnedMedal.medal_id == Medal.id, EarnedMedal.person_id == person_id)
        with self.tx() as s:
            rows = s.execute(select(Medal, EarnedMedal).outerjoin(EarnedMedal, owned).order_by(Medal.id))
            return [(medal, earned) for medal, earned in rows]

    def earned(self, person_id: UUID, medal_id: UUID | None) -> EarnedMedal | None:
        with self.tx() as s:
            return s.scalar(
                select(EarnedMedal).where(EarnedMedal.person_id == person_id, EarnedMedal.medal_id == medal_id)
            )

    def medal_count(self, person_id: UUID) -> int:
        return self.count(EarnedMedal, EarnedMedal.person_id == person_id)

    def badges(self, person_id: UUID) -> Sequence[str]:
        with self.tx() as s:
            return s.scalars(select(Badge.title).where(Badge.person_id == person_id).order_by(Badge.title)).all()

    def mark_shared(self, earned: EarnedMedal) -> None:
        with self.tx() as s:
            s.execute(update(EarnedMedal).where(EarnedMedal.id == earned.id).values(shared=True))

    def award(self, person_id: UUID, medal_id: UUID) -> bool:
        """Выдаёт медаль и знаки за размер коллекции. False, если уже выдана."""
        with self.tx() as s:
            enrolled = s.scalar(select(Person.id).where(Person.id == person_id, Person.step >= 0))
            if not enrolled or not s.get(Medal, medal_id):
                return False
            if not self.insert_new(EarnedMedal, person_id=person_id, medal_id=medal_id):
                return False
            count = self.medal_count(person_id)
            for limit, title in (*BADGES, (self.count(Medal), "💎 Полная коллекция")):
                if count >= limit:
                    self.insert_new(Badge, person_id=person_id, title=title)
            s.add(Event(person_id=person_id, kind="medal", detail=str(medal_id)))
        return True

    def count(self, model: type[AdvancedDeclarativeBase], *where: Any) -> int:
        with self.tx() as s:
            return s.scalar(select(func.count()).select_from(model).where(*where)) or 0

    # Карта группы

    def group_names(self, step: int) -> list[str]:
        visible = and_(Job.person_id == Person.id, Job.visible)
        with self.tx() as s:
            rows = s.execute(select(Person.alias, Job.title).outerjoin(Job, visible).where(Person.step == step)).all()
        with_jobs = step == self.course.employed
        return [
            alias + (f" — {title}" if with_jobs and title else "")
            for alias, title in sorted(rows, key=lambda r: russian_key(r.alias))
        ]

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
