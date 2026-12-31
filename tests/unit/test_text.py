import pytest

from ping2offer.text import clean, paged, russian_key, telegram_alias, to_int, to_uuid


@pytest.mark.parametrize(
    ("user", "alias"),
    [
        ({"username": "Net_Student", "first_name": "Сергей"}, "@Net_Student"),
        ({"first_name": "Илья", "last_name": "Фамилия"}, "Илья"),
        ({"first_name": "Анна-Мария 🙂"}, "Анна-Мария"),
        ({"first_name": "+7 888 123-45-67"}, "Ученик"),
        ({"first_name": "info@example.org"}, "Ученик"),
        ({"first_name": "@FakeAccount"}, "Ученик"),
        ({"first_name": "example.com"}, "Ученик"),
        ({"first_name": "🙂"}, "Ученик"),
        ({}, "Ученик"),
    ],
)
def test_alias_never_exposes_contacts(user, alias):
    assert telegram_alias(user, []) == alias


def test_alias_is_unique_ignoring_case():
    assert telegram_alias({"first_name": "Илья"}, ["илья", "ИЛЬЯ (2)"]) == "Илья (3)"
    assert telegram_alias({"username": "fox", "first_name": "Лис"}, ["@FOX"]) == "Лис"


def test_names_are_sorted_as_in_russian():
    names = ["Zed", "яна", "Ёжик", "Егор", "@fox", "Жанна", "7up", "anna"]
    assert sorted(names, key=russian_key) == ["@fox", "7up", "Егор", "Ёжик", "Жанна", "яна", "anna", "Zed"]


def test_input_helpers():
    assert clean("  a\u200b \x07 b  ") == "a b"
    assert to_int("-5") == -5
    assert [to_int(x) for x in (None, "", "1.5", "nan", "٣", "9" * 30)] == [None] * 6
    assert len(paged([], 5, "x:")) == 1


def test_uuid_from_button():
    assert str(to_uuid("019b77f2-5d6a-7c11-8a51-1c5c5ad4b7a1")) == "019b77f2-5d6a-7c11-8a51-1c5c5ad4b7a1"
    assert [to_uuid(x) for x in (None, "", "1", "abc")] == [None] * 4
