import asyncio

from typing import Any, Literal

from advanced_alchemy.types import DateTimeUTC
from alembic import context
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from common.models import Base
from core.db import engine, schema_transaction
from core.settings import settings


def render_item(kind: str, obj: Any, _: Any) -> str | Literal[False]:
    """Тип Advanced Alchemy импортирован в шаблоне миграции."""
    return repr(obj) if kind == "type" and isinstance(obj, DateTimeUTC) else False


def run(connection: Connection) -> None:
    """Пакетный режим нужен SQLite: он не умеет менять столбцы на месте. Ошибка откатывает миграцию целиком."""
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_item=render_item,
        render_as_batch=True,
        transactional_ddl=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_on_engine(engine: AsyncEngine) -> None:
    async with schema_transaction(engine) as connection:
        await connection.run_sync(run)
    await engine.dispose()


connectable = context.config.attributes.get("connection")
if isinstance(connectable, Connection):
    run(connectable)
elif isinstance(connectable, AsyncEngine):
    asyncio.run(run_on_engine(connectable))
elif connectable is None:
    settings.storage.DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    asyncio.run(run_on_engine(engine))
else:
    msg = f"Неизвестное подключение: {type(connectable).__name__}"
    raise TypeError(msg)
