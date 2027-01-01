import re
import unicodedata

from collections.abc import Iterable, Sequence
from typing import Final
from uuid import UUID


ALIAS_LIMIT: Final = 24
PHONE_DIGITS: Final = 7


def clean(s: str) -> str:
    s = "".join(c for c in s.strip() if not unicodedata.category(c).startswith("C"))
    return " ".join(s.split())


def fold(s: str) -> str:
    return unicodedata.normalize("NFKC", s).lower()


def tg_len(s: str) -> int:
    """Длина в UTF-16: так считает символы Telegram."""
    return len(s.encode("utf-16-le")) // 2


def to_int(s: str | None) -> int | None:
    """Число из callback_data. Клиент может прислать что угодно."""
    return int(s) if s and re.fullmatch(r"-?[0-9]{1,18}", s) else None


def to_uuid(s: str | None) -> UUID | None:
    try:
        return UUID(s) if s else None
    except ValueError:
        return None


def russian_key(s: str) -> tuple[list[tuple[int, str]], str, str]:
    """Порядок как в русской локали: знаки, цифры, кириллица, остальные буквы."""

    def weight(c: str) -> tuple[int, str]:
        if c == "ё":
            return 2, "е"
        if c.isdigit():
            return 1, c
        if not c.isalpha():
            return 0, c
        return (2 if "\u0400" <= c <= "\u04ff" else 3), c

    lower = unicodedata.normalize("NFC", s).lower()
    return [weight(c) for c in lower], lower, s.swapcase()


def chunks[T](*, items: Sequence[T], size: int) -> list[Sequence[T]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def clamp_page(*, page: int | None, pages: int) -> int:
    return max(0, min(pages - 1, page or 0))


def telegram_alias(*, username: str | None, first_name: str, taken_aliases: Iterable[str]) -> str:
    """Ник или имя из Telegram. Фамилия, телефон и числовой ID не используются."""
    taken = {fold(a) for a in taken_aliases}
    if re.fullmatch(r"[a-zA-Z0-9_]{1,32}", username or "") and fold(f"@{username}") not in taken:
        return f"@{username}"
    raw = unicodedata.normalize("NFKC", clean(first_name))
    sensitive = re.search(r"[@:/]|[A-Za-z0-9_]\.[A-Za-z0-9_]", raw) or len(re.findall(r"[0-9]", raw)) >= PHONE_DIGITS
    name = "" if sensitive else "".join(c for c in raw if unicodedata.category(c)[0] in "LMN" or c in " '’–-")
    has_letter = any(unicodedata.category(c)[0] == "L" for c in name)
    base = name.strip()[:ALIAS_LIMIT].strip() if has_letter else "Ученик"
    alias, n = base, 2
    while fold(alias) in taken:
        alias = f"{base} ({n})"
        n += 1
    return alias
