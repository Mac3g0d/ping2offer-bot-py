from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, declared_attr, mapped_column


class OwnedByPerson:
    """Запись ученика. Удаляется вместе с ним."""

    @declared_attr
    def person_id(cls) -> Mapped[UUID]:  # noqa: N805
        return mapped_column(ForeignKey("person.id", ondelete="CASCADE"))
