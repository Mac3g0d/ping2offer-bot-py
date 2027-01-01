from dataclasses import dataclass
from typing import Any
from uuid import UUID

from aiogram.types import CallbackQuery, TelegramObject

from common.text import to_int, to_uuid
from modules.course.request import Request


@dataclass(frozen=True)
class Args:
    """Аргументы кнопки. Их можно подделать, поэтому отсутствующие и неверные значения становятся None."""

    values: tuple[str, ...]

    def text(self, i: int) -> str:
        return self.values[i] if i < len(self.values) else ""

    def number(self, i: int) -> int | None:
        return to_int(self.text(i))

    def uuid(self, i: int) -> UUID | None:
        return to_uuid(self.text(i))


class Action:
    """Кнопка вида «действие:аргумент:…».

    CallbackData из aiogram не подходит: она требует точного числа аргументов, а в доставленных кнопках их может быть меньше.
    """

    def __init__(self, *names: str) -> None:
        self.names = names

    async def __call__(self, callback: CallbackQuery) -> dict[str, Any] | bool:
        name, *values = (callback.data or "").split(":")
        return {"args": Args(tuple(values))} if name in self.names else False


async def is_unpaired(_: TelegramObject, request: Request) -> bool:
    return not request.owner_id


async def is_teacher(_: TelegramObject, request: Request) -> bool:
    return request.is_teacher


async def is_student(_: TelegramObject, request: Request) -> bool:
    return request.is_student


async def is_member(_: TelegramObject, request: Request) -> bool:
    return request.is_teacher or request.is_student
