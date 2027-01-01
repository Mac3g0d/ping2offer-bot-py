from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy import BigInteger
from sqlalchemy.orm import Mapped, mapped_column

from common.models.base import Base


class Person(Base, UUIDv7AuditBase):
    """Ученик или заявка, у заявки step равен -1."""

    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    alias: Mapped[str]
    step: Mapped[int] = mapped_column(default=-1, index=True)
    revision: Mapped[int] = mapped_column(default=0)
