import pytest

from ping2offer.clock import calendar, migrate_zone, next_month, previous_month, russian_zone
from tests.constants import MONDAY, ms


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
