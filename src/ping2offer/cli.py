"""Команды: run (по умолчанию), pair, backup."""

import argparse
import asyncio
import logging
import os
import secrets
import sys

from pydantic import ValidationError

from .app import App
from .clock import now_ms
from .course import Course
from .db import Database, copy_database, make_engine
from .migrate import upgrade
from .settings import ConfigError, Settings
from .telegram import Telegram, TelegramError

PAIR_TTL_MS = 600_000


def open_database(settings: Settings) -> Database:
    course = Course.load(settings.course_file)
    engine = make_engine(settings.database)
    try:
        upgrade(engine, backup_dir=settings.data_dir)
        return Database(engine, course)
    except BaseException:
        engine.dispose()
        raise


async def run(settings: Settings, db: Database) -> None:
    api = Telegram(settings.read_token())
    try:
        await App(db, api).run()
    finally:
        await api.close()


def pair(db: Database) -> int:
    if db.val("owner"):
        print("Преподаватель уже подключён. Открой /start в личном чате.")
        return 0
    if not db.val("username"):
        print("Бот ещё не готов. Проверь логи и повтори команду.", file=sys.stderr)
        return 1
    code = secrets.token_hex(16)
    with db.tx():
        db.set("pair", code)
        db.set("until", now_ms() + PAIR_TTL_MS)
    print(
        f"Открой личный чат @{db.val('username')} и отправь команду в течение 10 минут. "
        f"Никому её не пересылай.\n/start {code}"
    )
    return 0


def backup(settings: Settings, db: Database) -> int:
    path = settings.data_dir / f"backup-{now_ms()}.sqlite"
    copy_database(db.engine, path)
    print(path.resolve())
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ping2offer", description="Telegram-бот Ping2Offer")
    parser.add_argument("command", nargs="?", default="run", choices=("run", "pair", "backup"))
    command = parser.parse_args(argv).command
    os.umask(0o077)  # база и копии доступны только владельцу
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # INFO печатает URL вместе с токеном

    try:
        settings = Settings()
        db = open_database(settings)
        try:
            if command == "pair":
                return pair(db)
            if command == "backup":
                return backup(settings, db)
            asyncio.run(run(settings, db))
        finally:
            db.close()
    except (ConfigError, TelegramError) as e:
        logging.error("%s", e)
        return 1
    except ValidationError as e:
        fields = ", ".join(str(err["loc"][0]) for err in e.errors() if err["loc"])
        logging.error("Проверь переменные окружения: %s", fields)
        return 1
    return 0
