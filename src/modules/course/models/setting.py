from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy.orm import Mapped, mapped_column

from common.models.base import Base


class Setting(Base, UUIDv7AuditBase):
    key: Mapped[str] = mapped_column(unique=True)
    value: Mapped[str]
