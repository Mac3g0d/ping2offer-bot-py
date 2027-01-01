from uuid import UUID

from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from common.models.base import Base
from modules.course.models.owned import OwnedByPerson


class EarnedMedal(OwnedByPerson, Base, UUIDv7AuditBase):
    __table_args__ = (UniqueConstraint("person_id", "medal_id"),)

    medal_id: Mapped[UUID] = mapped_column(ForeignKey("medal.id"))
    shared: Mapped[bool] = mapped_column(default=False)
