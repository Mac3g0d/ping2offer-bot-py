import json

from pathlib import Path
from typing import Final

from modules.course.consts import BLITZ_SIZE, CHOICES, SECTIONS


type Bank = dict[str, list[list[str]]]

QUESTION_FIELDS: Final = CHOICES + 2


def load_bank(path: Path) -> Bank:
    """Каждый вопрос: текст, верный ответ, два неверных, пояснение. Бросает ValueError, если раздел испорчен."""
    bank: Bank = json.loads(path.read_text(encoding="utf-8"))
    for section in SECTIONS:
        rows = bank.get(section, [])
        broken = any(
            len(row) != QUESTION_FIELDS or not all(value.strip() for value in row) or len(set(row[1:-1])) != CHOICES for row in rows
        )
        if len(rows) < BLITZ_SIZE or broken:
            msg = f"Проверь вопросы {section}"
            raise ValueError(msg)
    return bank


BANK: Final = load_bank(Path(__file__).with_name("questions.json"))
