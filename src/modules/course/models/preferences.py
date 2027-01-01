from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy import BigInteger, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from common.clock import MOSCOW
from common.enum import Mute
from common.models.base import Base
from modules.course.models.owned import OwnedByPerson


class Preferences(OwnedByPerson, Base, UUIDv7AuditBase):
    """Часовой пояс и рассылка.

    Пояс pending включается после until_day. До момента attempt (мс Unix) вопрос повторно не отправляется.
    """

    __table_args__ = (UniqueConstraint("person_id"),)

    zone: Mapped[str] = mapped_column(default=MOSCOW)
    pending: Mapped[str | None]
    until_day: Mapped[str | None]
    muted: Mapped[int] = mapped_column(default=Mute.OFF)
    last_send: Mapped[str | None]
    attempt: Mapped[int] = mapped_column(BigInteger, default=0)
    tries: Mapped[int] = mapped_column(default=0)
