from typing import Any, Literal

from advanced_alchemy.types import GUID, DateTimeUTC
from alembic import context
from sqlalchemy import Connection

from ping2offer.db import make_engine
from ping2offer.models import metadata
from ping2offer.settings import Settings


def render_item(kind: str, obj: Any, _: Any) -> str | Literal[False]:
    """Типы Advanced Alchemy импортированы в шаблоне миграции."""
    return repr(obj) if kind == "type" and isinstance(obj, GUID | DateTimeUTC) else False


def compare_type(context: Any, column: Any, model_column: Any, found: Any, expected: Any) -> bool | None:
    """SQLite показывает BINARY(16) как NUMERIC, поэтому для UUID сравнение типов бесполезно."""
    return False if isinstance(expected, GUID) else None


def run(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=metadata,
        compare_type=compare_type,
        render_item=render_item,
        render_as_batch=True,  # SQLite не умеет менять столбцы на месте
        transactional_ddl=True,  # ошибка в миграции откатывает её целиком
    )
    with context.begin_transaction():
        context.run_migrations()


# Соединение передают запуск бота и pytest-alembic, при вызове alembic из консоли его нет.
connectable = context.config.attributes.get("connection")
if isinstance(connectable, Connection):
    run(connectable)
else:
    with (connectable or make_engine(Settings().database)).connect() as connection:
        run(connection)
        connection.commit()
