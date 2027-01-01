from dataclasses import dataclass, field

from common.keyboard import HOME, Keyboard


@dataclass(frozen=True)
class Screen:
    """Готовое сообщение. Собирается внутри транзакции, отправляется после неё."""

    text: str
    keyboard: Keyboard = field(default_factory=lambda: [HOME])
