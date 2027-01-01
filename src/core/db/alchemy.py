from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import URL, Connection, event
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, async_sessionmaker, create_async_engine

from common.exceptions import ConfigError
from core.consts import SQLITE_BUSY_TIMEOUT_SECONDS
from core.settings import settings


def build_engine(path: Path) -> AsyncEngine:
    """Транзакции открывает SQLAlchemy, а не драйвер, и каждая сразу берёт блокировку записи.

    Рядом могут работать рассылка и команды pair и backup. С отложенной блокировкой переход от чтения к записи
    завершался бы ошибкой «database is locked».
    """
    engine = create_async_engine(
        URL.create("sqlite+aiosqlite", database=str(path)),
        connect_args={"timeout": SQLITE_BUSY_TIMEOUT_SECONDS},
    )

    @event.listens_for(engine.sync_engine, "connect")
    def on_connect(connection: Any, _: Any) -> None:
        connection.isolation_level = None
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    @event.listens_for(engine.sync_engine, "begin")
    def on_begin(connection: Connection) -> None:
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


@asynccontextmanager
async def schema_transaction(engine: AsyncEngine) -> AsyncGenerator[AsyncConnection]:
    """Транзакция для миграций с выключенными внешними ключами.

    SQLite меняет таблицу через удаление и создание заново. С включёнными ключами удаление person стёрло бы
    все записи учеников. PRAGMA внутри транзакции не действует, поэтому выполняется до неё напрямую в драйвере.
    Бросает ConfigError и откатывает изменения, если после миграции связи нарушены.
    """
    async with engine.connect() as connection:
        driver: Any = (await connection.get_raw_connection()).driver_connection
        await driver.execute("PRAGMA foreign_keys=OFF")
        try:
            async with connection.begin():
                yield connection
                if (await connection.exec_driver_sql("PRAGMA foreign_key_check")).first():
                    msg = "Миграция нарушила связи между таблицами. База осталась прежней."
                    raise ConfigError(msg)
        finally:
            await driver.execute("PRAGMA foreign_keys=ON")


engine = build_engine(settings.storage.database)
sessions = async_sessionmaker(engine, expire_on_commit=False)
