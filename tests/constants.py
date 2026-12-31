"""Общие значения тестов: участники, группа, время."""

from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent.parent
TOKEN = "123456:" + "A" * 35

TEACHER = 901
ILYA, TIMUR, NEWCOMER = 1, 2, 3  # Telegram ID
GROUP = -100
BOARD_POST = 18

SECOND, HOUR, DAY = 1000, 3_600_000, 86_400_000


def ms(iso: str) -> int:
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


MONDAY = ms("2027-01-04T07:00:00Z")  # 10:00 в Москве
