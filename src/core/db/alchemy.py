from pathlib import Path
from typing import Any

from sqlalchemy import URL, Connection, event
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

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


engine = build_engine(settings.storage.database)
sessions = async_sessionmaker(engine, expire_on_commit=False)
