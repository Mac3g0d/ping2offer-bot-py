"""Рассылка вопроса дня."""

from ping2offer.telegram import TelegramError
from tests.constants import DAY, HOUR, ILYA, MONDAY, TIMUR
from tests.factories import PersonFactory


async def test_delivery_at_ten_local_time_once_a_day(chat, clock, timur, quiz):
    quiz.set_zone(timur.id, "Asia/Yakutsk")
    clock.time = MONDAY + DAY - 6 * HOUR - 60_000
    await chat.bot.tick()
    assert not chat.calls
    clock.time += 60_000
    await chat.bot.tick()
    assert [c["chat_id"] for c in chat.calls] == [TIMUR]
    clock.time = MONDAY + DAY
    await chat.bot.tick()
    chat.restart()
    await chat.bot.tick()
    assert [c["chat_id"] for c in chat.calls] == [TIMUR, ILYA]
    clock.time += 12 * HOUR
    await chat.bot.tick()
    assert len(chat.calls) == 2


async def test_late_first_start_sends_nothing_today(paired, clock):
    paired.db.set("quiz_started", MONDAY + HOUR)
    PersonFactory.create_sync()
    clock.time = MONDAY + 2 * HOUR
    await paired.bot.tick()
    assert not paired.calls
    clock.time = MONDAY + DAY
    await paired.bot.tick()
    assert len(paired.calls) == 1


async def test_failed_delivery_retries_same_question(chat, timur, clock):
    chat.db.remove(timur)
    chat.fail = lambda method, payload: TelegramError()
    await chat.bot.tick()
    chat.fail = lambda method, payload: None
    await chat.bot.tick()
    assert len(chat.calls) == 1, "повтор не раньше чем через минуту"
    clock.time += 61_000
    await chat.bot.tick()
    assert len(chat.calls) == 2
    assert chat.calls[0]["reply_markup"] == chat.calls[1]["reply_markup"]


async def test_rate_limit_pauses_whole_batch(chat):
    chat.fail = lambda method, payload: TelegramError(429, retry_after=30)
    await chat.bot.tick()
    assert len(chat.calls) == 1


async def test_student_can_opt_out(chat):
    await chat.tap(ILYA, "zone")
    await chat.click(ILYA, "Отключить рассылку")
    chat.calls.clear()
    await chat.say(ILYA, "/start")
    chat.calls.clear()
    await chat.bot.tick()
    assert ILYA not in [c["chat_id"] for c in chat.calls], "/start не отменяет выбор ученика"
    await chat.tap(ILYA, "on")
    await chat.bot.tick()
    assert chat.calls[-1]["chat_id"] == ILYA


async def test_delivery_resumes_after_unblocking(chat, clock):
    chat.fail = lambda method, payload: TelegramError(403) if payload.get("chat_id") == ILYA else None
    await chat.bot.tick()
    chat.fail = lambda method, payload: None
    clock.time += DAY
    chat.calls.clear()
    await chat.bot.tick()
    assert [c["chat_id"] for c in chat.calls] == [TIMUR]
    await chat.say(ILYA, "/start")
    await chat.bot.tick()
    assert "Вопрос дня" in chat.sent(ILYA)[-1]
