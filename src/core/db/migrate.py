from pathlib import Path

import structlog

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, inspect
from sqlalchemy.ext.asyncio import AsyncEngine

from common.clock import now_ms
from common.exceptions import ConfigError
from core.consts import PROJECT_ROOT
from core.db.alchemy import schema_transaction
from core.db.backup import copy_database


log = structlog.get_logger(__name__)


def alembic_config() -> Config:
    return Config(toml_file=PROJECT_ROOT / "pyproject.toml")


def _inspect(connection: Connection) -> tuple[str | None, bool]:
    return MigrationContext.configure(connection).get_current_revision(), bool(inspect(connection).get_table_names())


def _upgrade(connection: Connection) -> None:
    config = alembic_config()
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


async def upgrade_database(*, engine: AsyncEngine, path: Path) -> None:
    """Применяет новые миграции одной транзакцией. Непустую базу сначала копирует рядом.

    При ошибке база остаётся прежней, поэтому копия удаляется: иначе каждый перезапуск добавлял бы ещё одну.
    Бросает ConfigError, если таблицы в базе есть, а версии схемы нет: это база прежнего бота.
    """
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    head = ScriptDirectory.from_config(alembic_config()).get_current_head()
    async with engine.connect() as connection:
        current, has_data = await connection.run_sync(_inspect)
    if current == head:
        return
    if has_data and current is None:
        msg = "Базу создал прежний бот, её формат не подходит. Убери файл course.sqlite из каталога данных."
        raise ConfigError(msg)
    target = path.with_name(f"backup-{now_ms()}-before-{head}.sqlite")
    try:
        if has_data:
            await copy_database(source=path, target=target)
            log.info("database copied before schema upgrade", path=str(target))
        async with schema_transaction(engine) as connection:
            await connection.run_sync(_upgrade)
    except Exception:
        target.unlink(missing_ok=True)
        raise
