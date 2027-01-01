from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped

from common.models.base import Base
from modules.course.models.owned import OwnedByPerson


class Interview(OwnedByPerson, Base, UUIDv7AuditBase):
    """Число подтверждённых собеседований за месяц."""

    __table_args__ = (UniqueConstraint("person_id", "month"), CheckConstraint("n >= 0", name="n_not_negative"))

    month: Mapped[str]
    n: Mapped[int]
