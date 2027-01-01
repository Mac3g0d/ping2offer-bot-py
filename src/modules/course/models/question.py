from typing import Any
from uuid import uuid4

from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy import JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from common.models.base import Base
from modules.course.models.owned import OwnedByPerson


class Question(OwnedByPerson, Base, UUIDv7AuditBase):
    """Выданный вопрос и ответ на него.

    number — индекс в разделе банка. В body лежат prompt, options, key и note: правка банка не меняет выданное.
    """

    __table_args__ = (UniqueConstraint("person_id", "kind", "period", "slot"),)

    kind: Mapped[str]
    period: Mapped[str]
    slot: Mapped[int]
    section: Mapped[str]
    number: Mapped[int]
    token: Mapped[str] = mapped_column(unique=True, default=lambda: str(uuid4()))
    body: Mapped[dict[str, Any]] = mapped_column(JSON)
    choice: Mapped[int | None]
    correct: Mapped[int | None]
    xp: Mapped[int | None]
    streak: Mapped[int | None]
    answered: Mapped[str | None] = mapped_column(index=True)
