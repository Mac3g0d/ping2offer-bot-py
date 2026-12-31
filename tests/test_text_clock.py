import pytest
from conftest import MONDAY, ms

from ping2offer.clock import calendar, migrate_zone, next_month, previous_month, russian_zone
from ping2offer.text import clean, paged, russian_key, telegram_alias, to_int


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


def test_calendar_uses_local_day_and_monday():
    sunday = ms("2027-01-03T17:00:00Z")
    assert calendar(sunday).week == "2026-12-28"
    assert calendar(sunday, "Asia/Yakutsk").week == "2027-01-04"
    assert calendar(MONDAY).time == "10:00"


def test_month_arithmetic():
    assert (previous_month("2027-01"), next_month("2026-12"), next_month("2027-01")) == (
        "2026-12", "2027-01", "2027-02",
    )  # fmt: skip


@pytest.mark.parametrize(
    ("raw", "zone"),
    [
        ("+05:00", "Asia/Yekaterinburg"),
        ("UTC+3", "Europe/Moscow"),
        ("Asia/Omsk", "Asia/Omsk"),
        ("+05:30", None),
        ("UTC+1", None),
        ("+13", None),
        ("Europe/Paris", None),
        (None, None),
    ],
)
def test_only_russian_zones(raw, zone):
    assert russian_zone(raw) == zone


def test_legacy_zones_keep_offset_or_become_moscow():
    assert migrate_zone("Asia/Dubai", MONDAY) == "Europe/Samara"
    assert migrate_zone("America/New_York", MONDAY) == "Europe/Moscow"
    assert migrate_zone("Asia/Kolkata", MONDAY) == "Europe/Moscow"
    assert migrate_zone("Нет/Такого", MONDAY) == "Europe/Moscow"
