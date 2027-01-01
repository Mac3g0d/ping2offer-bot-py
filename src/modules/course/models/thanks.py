from uuid import UUID

from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from common.models.base import Base


class Thanks(Base, UUIDv7AuditBase):
    __table_args__ = (UniqueConstraint("actor_id", "helper_id", "month"),)

    actor_id: Mapped[UUID] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"))
    helper_id: Mapped[UUID] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), index=True)
    month: Mapped[str]
