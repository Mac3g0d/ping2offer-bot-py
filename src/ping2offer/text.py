"""Текст и кнопки: очистка ввода, сортировка имён, разбивка на страницы."""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from uuid import UUID

type Button = dict[str, str]
type Keyboard = list[list[Button]]


def btn(text: str, callback_data: str) -> Button:
    return {"text": text, "callback_data": callback_data}


HOME = [btn("Главное меню", "home")]
AWARDS_BUTTON = btn("Мои награды", "awards")


def clean(s: str) -> str:
    """Убирает управляющие символы и лишние пробелы."""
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


def russian_key(s: str) -> tuple:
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


def chunks[T](items: Sequence[T], n: int) -> list[Sequence[T]]:
    return [items[i : i + n] for i in range(0, len(items), n)]


def arrows(page: int, pages: int, prefix: str, back: str = "Назад", more: str = "Ещё") -> Keyboard:
    """Ряд навигации или пустой список, если страница одна."""
    nav = []
    if page > 0:
        nav.append(btn(back, f"{prefix}{page - 1}"))
    if page + 1 < pages:
        nav.append(btn(more, f"{prefix}{page + 1}"))
    return [nav] if nav else []


def clamp_page(page: int | None, pages: int) -> int:
    return max(0, min(pages - 1, page or 0))


def paged(rows: Keyboard, page: int | None, prefix: str) -> Keyboard:
    pages = chunks(rows, 8)
    current = clamp_page(page, len(pages))
    return [*(pages[current] if pages else []), *arrows(current, len(pages), prefix), HOME]


def telegram_alias(user: dict, taken_aliases: Iterable[str]) -> str:
    """Ник или имя из Telegram. Фамилия, телефон и числовой ID не используются."""
    taken = {fold(a) for a in taken_aliases}
    username = user.get("username") or ""
    if re.fullmatch(r"[a-zA-Z0-9_]{1,32}", username) and fold("@" + username) not in taken:
        return "@" + username
    raw = unicodedata.normalize("NFKC", clean(user.get("first_name") or ""))
    sensitive = re.search(r"[@:/]|[A-Za-z0-9_]\.[A-Za-z0-9_]", raw) or len(re.findall(r"[0-9]", raw)) >= 7
    name = "" if sensitive else "".join(c for c in raw if unicodedata.category(c)[0] in "LMN" or c in " '’–-")
    has_letter = any(unicodedata.category(c)[0] == "L" for c in name)
    base = name.strip()[:24].strip() if has_letter else "Ученик"
    alias, n = base, 2
    while fold(alias) in taken:
        alias = f"{base} ({n})"
        n += 1
    return alias
