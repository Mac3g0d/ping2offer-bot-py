"""Обновление схемы при запуске."""

import logging
from importlib.resources import files
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect

from .clock import now_ms
from .db import copy_database

log = logging.getLogger(__name__)


def alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(files(__package__) / "migrations").replace("%", "%%"))
    config.set_main_option("path_separator", "os")
    return config


def upgrade(engine: Engine, backup_dir: Path | None = None) -> None:
    """Применяет новые миграции одной транзакцией. Непустую базу сначала копирует."""
    config = alembic_config()
    head = ScriptDirectory.from_config(config).get_current_head()
    with engine.connect() as connection:
        current = MigrationContext.configure(connection).get_current_revision()
        has_data = bool(inspect(connection).get_table_names())
    if current == head:
        return
    if has_data and backup_dir:
        path = backup_dir / f"backup-{now_ms()}-before-{head}.sqlite"
        copy_database(engine, path)
        log.info("Схема базы обновляется. Копия прежней базы: %s", path)
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
