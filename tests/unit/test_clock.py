import pytest

from common.clock import calendar, next_month, previous_month, russian_zone
from tests.consts import MONDAY, ms


@pytest.mark.parametrize(("zone", "week"), [("Europe/Moscow", "2026-12-28"), ("Asia/Yakutsk", "2027-01-04")])
def test_week_depends_on_local_day(zone: str, week: str) -> None:
    sunday_evening = ms("2027-01-03T17:00:00Z")

    assert calendar(ms=sunday_evening, zone=zone).week == week, "неделя посчитана не по местному времени"


def test_calendar_uses_moscow_by_default() -> None:
    assert calendar(ms=MONDAY).time == "10:00", "неверное местное время"


@pytest.mark.parametrize(("month", "following"), [("2026-12", "2027-01"), ("2027-01", "2027-02")])
def test_months_are_adjacent(month: str, following: str) -> None:
    assert next_month(month) == following, "неверный следующий месяц"
    assert previous_month(following) == month, "неверный предыдущий месяц"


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
def test_only_russian_zones_are_accepted(raw: str | None, zone: str | None) -> None:
    assert russian_zone(raw) == zone, "неверный разбор пояса"
