import argparse
import asyncio
import os
import secrets
import sys

import structlog

from aiogram.exceptions import AiogramError

from app import build_bot, run
from common.clock import now_ms
from common.enum import SettingKey
from common.exceptions import ConfigError
from core.consts import PAIR_CODE_TTL_MS
from core.db import copy_database, engine, sessions, upgrade_database
from core.log import setup_logging
from core.settings import settings
from modules.course.services import SettingService


log = structlog.get_logger(__name__)


async def start() -> None:
    bot = build_bot(settings.telegram.read_token())
    try:
        await run(bot=bot, sessions=sessions)
    finally:
        await bot.session.close()


async def pair() -> None:
    """Бросает ConfigError, пока бот ни разу не запускался: адрес личного чата ещё неизвестен."""
    async with sessions.begin() as session:
        service = SettingService(session=session)
        username = await service.text(SettingKey.USERNAME)
        if await service.text(SettingKey.OWNER):
            sys.stdout.write("Преподаватель уже подключён. Открой /start в личном чате.\n")
            return
        if not username:
            msg = "Бот ещё не готов. Проверь логи и повтори команду."
            raise ConfigError(msg)
        code = secrets.token_hex(16)
        await service.put(key=SettingKey.PAIR_CODE, value=code)
        await service.put(key=SettingKey.PAIR_UNTIL, value=now_ms() + PAIR_CODE_TTL_MS)
    sys.stdout.write(
        f"Открой личный чат @{username} и отправь команду в течение 10 минут. Никому её не пересылай.\n/start {code}\n",
    )


async def backup() -> None:
    target = settings.storage.DATA_DIR / f"backup-{now_ms()}.sqlite"
    await copy_database(source=settings.storage.database, target=target)
    sys.stdout.write(f"{target.resolve()}\n")


COMMANDS = {"run": start, "pair": pair, "backup": backup}


async def execute(name: str) -> int:
    try:
        await upgrade_database(engine=engine, path=settings.storage.database)
        await COMMANDS[name]()
    except (ConfigError, AiogramError) as e:
        log.error("command failed", command=name, reason=str(e))  # noqa: TRY400
        return 1
    finally:
        await engine.dispose()
    return 0


def main() -> int:
    """База и копии доступны только владельцу, поэтому маска прав задаётся до любых файлов."""
    parser = argparse.ArgumentParser(prog="ping2offer", description="Telegram-бот Ping2Offer")
    parser.add_argument("command", nargs="?", default="run", choices=tuple(COMMANDS))
    command = parser.parse_args().command
    os.umask(0o077)
    setup_logging()
    return asyncio.run(execute(command))


if __name__ == "__main__":
    sys.exit(main())
