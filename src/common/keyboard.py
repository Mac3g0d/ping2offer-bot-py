from collections.abc import Sequence
from typing import Final

from aiogram.types import InlineKeyboardButton

from common.text import chunks, clamp_page


type Row = list[InlineKeyboardButton]
type Keyboard = list[Row]

ROWS_PER_PAGE: Final = 8


def btn(*, text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


HOME: Final = [btn(text="Главное меню", data="home")]
AWARDS_BUTTON: Final = btn(text="Мои награды", data="awards")


def arrows(*, page: int, pages: int, prefix: str, back: str = "Назад", more: str = "Ещё") -> Keyboard:
    """Ряд навигации или пустой список, если страница одна."""
    row = []
    if page > 0:
        row.append(btn(text=back, data=f"{prefix}{page - 1}"))
    if page + 1 < pages:
        row.append(btn(text=more, data=f"{prefix}{page + 1}"))
    return [row] if row else []


def paged(*, rows: Sequence[Row], page: int | None, prefix: str) -> Keyboard:
    pages = chunks(items=rows, size=ROWS_PER_PAGE)
    current = clamp_page(page=page, pages=len(pages))
    return [*(pages[current] if pages else []), *arrows(page=current, pages=len(pages), prefix=prefix), HOME]
