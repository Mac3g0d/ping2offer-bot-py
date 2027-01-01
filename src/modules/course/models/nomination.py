from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from common.models.base import Base
from modules.course.models.owned import OwnedByPerson


class Nomination(OwnedByPerson, Base, UUIDv7AuditBase):
    __table_args__ = (UniqueConstraint("person_id", "month", "kind"),)

    month: Mapped[str] = mapped_column(index=True)
    kind: Mapped[str]
    xp: Mapped[int]
