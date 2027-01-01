from uuid import uuid4

from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from common.models.base import Base
from modules.course.models.owned import OwnedByPerson


class Job(OwnedByPerson, Base, UUIDv7AuditBase):
    __table_args__ = (UniqueConstraint("person_id"),)

    title: Mapped[str]
    visible: Mapped[bool] = mapped_column(default=False)
    token: Mapped[str] = mapped_column(default=lambda: str(uuid4()))
