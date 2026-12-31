"""Время ученика: календарь, часовые пояса России, арифметика дат.

Моменты времени — целые миллисекунды Unix, даты — строки ГГГГ-ММ-ДД, как в базе.
"""

import re
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

MOSCOW = "Europe/Moscow"
KALININGRAD = "Europe/Kaliningrad"  # самый западный пояс, месяц заканчивается в нём последним

# Порядок менять нельзя: индексы записаны в кнопках уже доставленных сообщений.
CITIES = (
    ("Москва", MOSCOW, 3),
    ("Калининград", KALININGRAD, 2),
    ("Самара", "Europe/Samara", 4),
    ("Екатеринбург", "Asia/Yekaterinburg", 5),
    ("Омск", "Asia/Omsk", 6),
    ("Новосибирск", "Asia/Novosibirsk", 7),
    ("Красноярск", "Asia/Krasnoyarsk", 7),
    ("Иркутск", "Asia/Irkutsk", 8),
    ("Якутск", "Asia/Yakutsk", 9),
    ("Владивосток", "Asia/Vladivostok", 10),
    ("Магадан", "Asia/Magadan", 11),
    ("Камчатка", "Asia/Kamchatka", 12),
)
MONTHS = [
    "январь",
    "февраль",
    "март",
    "апрель",
    "май",
    "июнь",
    "июль",
    "август",
    "сентябрь",
    "октябрь",
    "ноябрь",
    "декабрь",
]


def now_ms() -> int:
    return time.time_ns() // 1_000_000


@dataclass(frozen=True)
class Calendar:
    day: str
    time: str
    month: str
    week: str  # понедельник текущей недели
    zone: str


def calendar(ms: int, zone: str = MOSCOW) -> Calendar:
    t = datetime.fromtimestamp(ms / 1000, UTC).astimezone(ZoneInfo(zone))
    day = t.date()
    monday = day - timedelta(days=day.weekday())
    return Calendar(day.isoformat(), f"{t:%H:%M}", day.isoformat()[:7], monday.isoformat(), zone)


def shift(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def day_number(day: str) -> int:
    return date.fromisoformat(day).toordinal() - date(1970, 1, 1).toordinal()


def previous_month(month: str) -> str:
    return shift(month + "-01", -1)[:7]


def next_month(month: str) -> str:
    return shift(month + "-01", 31)[:7]


def month_title(month: str) -> str:
    return f"{MONTHS[int(month[5:]) - 1]} {month[:4]} г."


def midnight_after(day: str, zone: str) -> int:
    """Первый момент следующего дня в заданном поясе."""
    return int(datetime.fromisoformat(shift(day, 1)).replace(tzinfo=ZoneInfo(zone)).timestamp() * 1000)


def zone_for(hours: float) -> str | None:
    return next((zone for _, zone, h in CITIES if h == hours), None)


def russian_zone(raw: str | None) -> str | None:
    """Имя пояса из списка или смещение вида +05:00, UTC+5."""
    if any(raw == zone for _, zone, _ in CITIES):
        return raw
    match = re.fullmatch(r"(?:UTC)?\+0?([2-9]|1[0-2])(?::00)?", raw or "", re.IGNORECASE)
    return zone_for(int(match[1])) if match else None


def zone_name(zone: str) -> str:
    name, _, hours = next((c for c in CITIES if c[1] == zone), CITIES[0])
    return f"{name} (UTC+{hours})"


def migrate_zone(raw: str, ms: int) -> str:
    """Старые зарубежные пояса: российский с тем же смещением или Москва."""
    if zone := russian_zone(raw):
        return zone
    try:
        offset = datetime.fromtimestamp(ms / 1000, ZoneInfo(raw)).utcoffset()
    except (ValueError, OSError, KeyError):  # ZoneInfoNotFoundError — подкласс KeyError
        return MOSCOW
    return zone_for(offset.total_seconds() / 3600) or MOSCOW
