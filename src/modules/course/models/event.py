from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy import Index
from sqlalchemy.orm import Mapped

from common.models.base import Base
from modules.course.models.owned import OwnedByPerson


class Event(OwnedByPerson, Base, UUIDv7AuditBase):
    __table_args__ = (Index("ix_event_person_id", "person_id"),)

    kind: Mapped[str]
    detail: Mapped[str]
