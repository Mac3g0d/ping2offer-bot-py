from typing import Any

from advanced_alchemy.base import UUIDv7AuditBase
from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column

from common.models.base import Base


class BlitzSet(Base, UUIDv7AuditBase):
    week: Mapped[str] = mapped_column(unique=True)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
