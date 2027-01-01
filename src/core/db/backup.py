import asyncio
import sqlite3

from contextlib import closing
from pathlib import Path


def _copy(*, source: Path, target: Path) -> None:
    target.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(source)) as original, closing(sqlite3.connect(target)) as copy:
        original.backup(copy)


async def copy_database(*, source: Path, target: Path) -> None:
    """Согласованный снимок базы, с которой в это время может работать бот."""
    await asyncio.to_thread(_copy, source=source, target=target)
