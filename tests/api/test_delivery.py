from unittest.mock import AsyncMock

import pytest

from aiogram.exceptions import TelegramNetworkError
from aiogram.methods import SendMessage
from aiogram.test import BotTestEnvironment

from common.enum import SettingKey
from modules.course.delivery import DailyDelivery
from modules.course.models import Person
from modules.course.services import PreferencesService, SettingService
from modules.course.telegram import Sessions
from tests.consts import DAY, HOUR, ILYA, MINUTE, MONDAY, RATE_LIMIT, TIMUR
from tests.fixtures.database import FakeClock
from tests.fixtures.telegram import Press, Sent


@pytest.mark.usefixtures("ilya")
@pytest.mark.parametrize(
    ("moment", "count"),
    [(MONDAY + DAY - MINUTE, 0), (MONDAY + DAY, 1), (MONDAY + DAY + 11 * HOUR - MINUTE, 1), (MONDAY + DAY + 11 * HOUR, 0)],
    ids=["09:59", "10:00", "20:59", "21:00"],
)
async def test_question_is_sent_during_the_day(sent: Sent, delivery: DailyDelivery, clock: FakeClock, moment: int, count: int) -> None:
    clock.time = moment

    await delivery.run()

    assert len(sent(ILYA)) == count, "неверное время рассылки"


@pytest.mark.usefixtures("ilya")
async def test_question_is_sent_by_local_time(
    bot_env: BotTestEnvironment,
    delivery: DailyDelivery,
    clock: FakeClock,
    timur: Person,
    sessions: Sessions,
) -> None:
    async with sessions.begin() as session:
        await PreferencesService(session=session).set_zone(person_id=timur.id, zone="Asia/Yakutsk", now=clock())
    clock.time = MONDAY + DAY - 6 * HOUR

    await delivery.run()

    assert [call.chat_id for call in bot_env.calls.all(SendMessage)] == [TIMUR], "рассылка не по местному времени"


@pytest.mark.usefixtures("ilya")
async def test_question_is_sent_once_a_day(sent: Sent, delivery: DailyDelivery, clock: FakeClock) -> None:
    clock.time = MONDAY + DAY
    await delivery.run()
    clock.time += HOUR

    await delivery.run()

    assert len(sent(ILYA)) == 1, "вопрос отправлен повторно"


@pytest.mark.usefixtures("ilya")
@pytest.mark.parametrize(("moment", "count"), [(MONDAY + 2 * HOUR, 0), (MONDAY + DAY, 1)], ids=["first day", "next day"])
async def test_late_first_start_sends_nothing_today(
    sent: Sent,
    clock: FakeClock,
    delivery: DailyDelivery,
    moment: int,
    count: int,
) -> None:
    async with delivery.sessions.begin() as session:
        await SettingService(session=session).put(key=SettingKey.QUIZ_STARTED, value=MONDAY + HOUR)
    clock.time = moment

    await delivery.run()

    assert len(sent(ILYA)) == count, "неверная рассылка после первого запуска"


@pytest.mark.usefixtures("ilya")
@pytest.mark.parametrize(("pause", "count"), [(0, 1), (MINUTE + 1, 2)], ids=["at once", "after a minute"])
async def test_failed_delivery_is_repeated_after_pause(
    bot_env: BotTestEnvironment,
    delivery: DailyDelivery,
    clock: FakeClock,
    pause: int,
    count: int,
) -> None:
    with bot_env.on(SendMessage).raises(TelegramNetworkError, "timeout"):
        await delivery.run()
    clock.time += pause

    await delivery.run()

    calls = bot_env.calls.all(SendMessage)
    assert len(calls) == count, "неверный момент повтора"
    assert calls[0].reply_markup == calls[-1].reply_markup, "повторно отправлен другой вопрос"


@pytest.mark.usefixtures("ilya", "timur")
async def test_rate_limit_pauses_whole_batch(bot_env: BotTestEnvironment, delivery: DailyDelivery) -> None:
    bot_env.on(SendMessage).raises(RATE_LIMIT)

    await delivery.run()

    assert bot_env.calls.count(SendMessage) == 1, "рассылка продолжилась вопреки лимиту"


@pytest.mark.usefixtures("ilya")
async def test_start_does_not_cancel_opt_out(bot_env: BotTestEnvironment, press: Press, delivery: DailyDelivery) -> None:
    await press(ILYA, "off")
    await bot_env.user(ILYA).send("/start")
    bot_env.calls.clear()

    await delivery.run()

    assert not bot_env.calls, "вопрос отправлен отказавшемуся"


@pytest.mark.usefixtures("ilya")
async def test_student_returns_to_delivery(bot_env: BotTestEnvironment, press: Press, delivery: DailyDelivery) -> None:
    await press(ILYA, "off")
    await press(ILYA, "on")

    await delivery.run()

    assert "Вопрос дня" in bot_env.chat(ILYA).messages[-1].text, "рассылка не включилась"


@pytest.mark.usefixtures("ilya")
@pytest.mark.parametrize(("returned", "count"), [(False, 0), (True, 1)], ids=["still blocked", "came back"])
async def test_delivery_waits_for_blocked_student(
    bot_env: BotTestEnvironment,
    clock: FakeClock,
    delivery: DailyDelivery,
    returned: bool,  # noqa: FBT001
    count: int,
) -> None:
    with bot_env.blocked(ILYA):
        await delivery.run()
    if returned:
        await bot_env.user(ILYA).send("/start")
    clock.time += DAY
    bot_env.calls.clear()

    await delivery.run()

    assert bot_env.calls.count(SendMessage) == count, "неверная рассылка заблокировавшему"


@pytest.mark.usefixtures("ilya", "timur")
async def test_failure_on_one_student_does_not_stop_others(delivery: DailyDelivery, monkeypatch: pytest.MonkeyPatch) -> None:
    show = AsyncMock(side_effect=[RuntimeError("сбой"), None])
    monkeypatch.setattr("modules.course.delivery.show", show)

    await delivery.run()

    assert [call.kwargs["chat_id"] for call in show.await_args_list] == [ILYA, TIMUR], "сбой на одном ученике остановил рассылку"
