from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped

from common.models.base import Base
from modules.course.models.owned import OwnedByPerson


class Milestone(OwnedByPerson, Base, UUIDv7AuditBase):
    __table_args__ = (UniqueConstraint("person_id", "event"),)

    event: Mapped[str]
    day: Mapped[str]
