"""Модели SQLAlchemy. Первичные ключи — UUIDv7 из Advanced Alchemy.

Даты и месяцы учёбы хранятся строками ГГГГ-ММ-ДД и ГГГГ-ММ: это дни в поясе ученика, а не моменты времени.
"""

from typing import Any
from uuid import UUID, uuid4

from advanced_alchemy.base import UUIDv7AuditBase, UUIDv7Base
from sqlalchemy import JSON, BigInteger, CheckConstraint, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

metadata = UUIDv7Base.metadata


class OwnedByPerson:
    """Запись ученика. Удаляется вместе с ним."""

    @declared_attr
    def person_id(cls) -> Mapped[UUID]:
        return mapped_column(ForeignKey("person.id", ondelete="CASCADE"))


class Setting(UUIDv7Base):
    key: Mapped[str] = mapped_column(unique=True)
    value: Mapped[str]


class Person(UUIDv7AuditBase):
    """Ученик или заявка (step = -1)."""

    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    alias: Mapped[str]
    step: Mapped[int] = mapped_column(default=-1, index=True)
    revision: Mapped[int] = mapped_column(default=0)


class Job(OwnedByPerson, UUIDv7Base):
    __table_args__ = (UniqueConstraint("person_id"),)

    title: Mapped[str]
    visible: Mapped[bool] = mapped_column(default=False)
    token: Mapped[str] = mapped_column(default=lambda: str(uuid4()))


class Event(OwnedByPerson, UUIDv7AuditBase):
    __table_args__ = (Index("ix_event_person_id", "person_id"),)

    kind: Mapped[str]
    detail: Mapped[str]


class Medal(UUIDv7Base):
    topic: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    task: Mapped[str]


class EarnedMedal(OwnedByPerson, UUIDv7AuditBase):
    __table_args__ = (UniqueConstraint("person_id", "medal_id"),)

    medal_id: Mapped[UUID] = mapped_column(ForeignKey("medal.id"))
    shared: Mapped[bool] = mapped_column(default=False)


class Badge(OwnedByPerson, UUIDv7Base):
    """Знак за размер коллекции."""

    __table_args__ = (UniqueConstraint("person_id", "title"),)

    title: Mapped[str]


class Preferences(OwnedByPerson, UUIDv7Base):
    """Часовой пояс и рассылка."""

    __table_args__ = (UniqueConstraint("person_id"),)

    zone: Mapped[str] = mapped_column(default="Europe/Moscow")
    pending: Mapped[str | None]  # пояс, который включится после until_day
    until_day: Mapped[str | None]
    joined_day: Mapped[str | None]  # день после выпавшей при смене пояса даты, серия сохраняется
    muted: Mapped[int] = mapped_column(default=0)  # 0 включена, 1 отключил ученик, 2 бот заблокирован
    last_send: Mapped[str | None]
    attempt: Mapped[int] = mapped_column(BigInteger, default=0)  # не раньше, мс Unix
    tries: Mapped[int] = mapped_column(default=0)


class Question(OwnedByPerson, UUIDv7Base):
    """Выданный вопрос и ответ на него."""

    __table_args__ = (UniqueConstraint("person_id", "kind", "period", "slot"),)

    kind: Mapped[str]  # day или week
    period: Mapped[str]
    slot: Mapped[int]
    section: Mapped[str]
    number: Mapped[int]  # индекс в разделе банка
    token: Mapped[str] = mapped_column(unique=True, default=lambda: str(uuid4()))
    body: Mapped[dict[str, Any]] = mapped_column(JSON)  # prompt, options, key, note
    choice: Mapped[int | None]
    correct: Mapped[int | None]
    xp: Mapped[int | None]
    streak: Mapped[int | None]
    answered: Mapped[str | None] = mapped_column(index=True)


class BlitzSet(UUIDv7Base):
    """Общие вопросы недели."""

    week: Mapped[str] = mapped_column(unique=True)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSON)


class Thanks(UUIDv7Base):
    __table_args__ = (UniqueConstraint("actor_id", "helper_id", "month"),)

    actor_id: Mapped[UUID] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"))
    helper_id: Mapped[UUID] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), index=True)
    month: Mapped[str]


class Milestone(OwnedByPerson, UUIDv7Base):
    __table_args__ = (UniqueConstraint("person_id", "event"),)

    event: Mapped[str]
    day: Mapped[str]


class Interview(OwnedByPerson, UUIDv7Base):
    __table_args__ = (UniqueConstraint("person_id", "month"), CheckConstraint("n >= 0", name="n_not_negative"))

    month: Mapped[str]
    n: Mapped[int]


class Nomination(OwnedByPerson, UUIDv7Base):
    __table_args__ = (UniqueConstraint("person_id", "month", "kind"),)

    month: Mapped[str] = mapped_column(index=True)
    kind: Mapped[str]
    xp: Mapped[int]
