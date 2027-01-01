from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy.orm import Mapped, mapped_column

from common.models.base import Base


class Medal(Base, UUIDv7AuditBase):
    topic: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    task: Mapped[str]
