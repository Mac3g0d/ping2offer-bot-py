import pytest

from common.keyboard import HOME, paged
from common.text import clean, russian_key, telegram_alias, to_int, to_uuid
from tests.consts import SHUFFLED_NAMES, SORTED_NAMES


@pytest.mark.parametrize(
    ("username", "first_name", "expected"),
    [
        ("Net_Student", "Сергей", "@Net_Student"),
        (None, "Анна-Мария 🙂", "Анна-Мария"),
        (None, "+7 888 123-45-67", "Ученик"),
        (None, "info@example.org", "Ученик"),
        (None, "@FakeAccount", "Ученик"),
        (None, "example.com", "Ученик"),
        (None, "🙂", "Ученик"),
        (None, "", "Ученик"),
    ],
)
def test_alias_never_exposes_contacts(username: str | None, first_name: str, expected: str) -> None:
    alias = telegram_alias(username=username, first_name=first_name, taken_aliases=[])

    assert alias == expected, "подпись раскрывает лишнее"


@pytest.mark.parametrize(
    ("username", "first_name", "taken", "expected"),
    [(None, "Илья", ["илья", "ИЛЬЯ (2)"], "Илья (3)"), ("fox", "Лис", ["@FOX"], "Лис")],
)
def test_alias_is_unique_ignoring_case(username: str | None, first_name: str, taken: list[str], expected: str) -> None:
    alias = telegram_alias(username=username, first_name=first_name, taken_aliases=taken)

    assert alias == expected, "подпись повторяет занятую"


def test_names_are_sorted_as_in_russian() -> None:
    names = sorted(SHUFFLED_NAMES, key=russian_key)

    assert names == SORTED_NAMES, "неверный порядок имён"


def test_clean_removes_control_characters() -> None:
    assert clean("  a\u200b \x07 b  ") == "a b", "остались невидимые символы"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("-5", -5), (None, None), ("", None), ("1.5", None), ("nan", None), ("٣", None), ("9" * 30, None)],
)
def test_to_int_rejects_forged_numbers(raw: str | None, expected: int | None) -> None:
    assert to_int(raw) == expected, "неверный разбор числа из кнопки"


@pytest.mark.parametrize("raw", [None, "", "1", "abc"])
def test_to_uuid_rejects_forged_values(raw: str | None) -> None:
    assert to_uuid(raw) is None, "принят неверный UUID"


def test_empty_list_has_only_home_button() -> None:
    assert paged(rows=[], page=5, prefix="x:") == [HOME], "лишние кнопки у пустого списка"
