import json

import pytest
from conftest import DAY, GROUP, HOUR, ILYA, MONDAY, NEWCOMER, TEACHER, TIMUR, ms

from ping2offer.quiz import BANK, bonus
from ping2offer.telegram import TelegramError


def test_question_bank():
    questions = [q for rows in BANK.values() for q in rows]
    assert len(questions) >= 270
    assert len({q[0] for q in questions}) == len(questions)


def test_bonus_cycle():
    assert [bonus(n) for n in (0, 1, 2, 3, 10, 11, 20, 21, 30, 31, 33)] == [0, 0, 0, 5, 5, 10, 10, 15, 15, 0, 5]


def test_daily_question_is_fixed_and_not_repeated(chat):
    assert chat.quiz.issue(NEWCOMER, "day") == []
    seen = set()
    for i in range(30):
        chat.time = MONDAY + i * DAY
        [row] = chat.quiz.issue(ILYA, "day")
        assert row["section"] == "1.1"
        assert chat.quiz.issue(ILYA, "day")[0]["token"] == row["token"]
        assert chat.answer(TIMUR, row) is None, "чужой вопрос"
        answered, again = chat.answer(ILYA, row)
        assert (answered["xp"], again) == (10 + bonus(i + 1), False)
        assert chat.answer(ILYA, row, right=False)[1] is True
        seen.add(row["question"])
    assert len(seen) == 30
    chat.db.run("UPDATE people SET step=5 WHERE id=1")
    assert chat.quiz.issue(ILYA, "day")[0]["section"] == "1.1", "сегодняшний вопрос не меняется"
    chat.time += DAY
    assert chat.answer(ILYA, row) is None, "вчерашний вопрос закрыт"
    assert chat.quiz.issue(ILYA, "day")[0]["section"] == "3.2"


def test_wrong_answer_keeps_streak_and_gap_breaks_it(chat):
    for i, right in enumerate([True, False, True]):
        chat.time = MONDAY + i * DAY
        row, _ = chat.answer(ILYA, chat.quiz.issue(ILYA, "day")[0], right)
        assert row["streak"] == i + 1
        assert row["xp"] == [10, 0, 15][i]
    chat.time += 2 * DAY
    assert chat.quiz.streak(ILYA, chat.quiz.local(ILYA)) == 0
    assert chat.answer(ILYA, chat.quiz.issue(ILYA, "day")[0])[0]["streak"] == 1


def test_weekly_blitz_is_shared_ordered_and_survives_restart(chat):
    mine, other = chat.quiz.issue(ILYA, "week"), chat.quiz.issue(TIMUR, "week")
    assert [r["question"] for r in mine] == [r["question"] for r in other]
    assert chat.answer(ILYA, mine[3]) is None, "вопросы идут по порядку"
    assert chat.answer(ILYA, mine[0])[0]["xp"] == 5
    chat.restart()
    for row in chat.quiz.issue(ILYA, "week")[1:]:
        chat.answer(ILYA, row)
    assert chat.total(ILYA) == 25
    assert chat.quiz.streak(ILYA, chat.quiz.local(ILYA)) == 0
    chat.time += 7 * DAY
    assert chat.answer(TIMUR, other[0]) is None
    following = chat.quiz.issue(ILYA, "week")
    assert not {r["question"] for r in mine} & {r["question"] for r in following}


async def test_question_screen_and_receipt(chat):
    await chat.say(ILYA, "/start")
    await chat.click(ILYA, "Вопрос дня")
    row = chat.quiz.issue(ILYA, "day")[0]
    question = json.loads(row["body"])
    action = f"answer:{row['token']}:{question['key']}"
    await chat.tap(ILYA, action)
    assert "✅ Верно!" in chat.text
    assert question["note"] in chat.text
    await chat.tap(ILYA, action)
    assert "уже учтён" in chat.text
    assert question["note"] not in chat.text
    assert chat.total(ILYA) == 10


@pytest.mark.parametrize("correct", [0, 3, 5])
async def test_blitz_summary(chat, correct):
    for i, row in enumerate(chat.quiz.issue(ILYA, "week")):
        choice = (json.loads(row["body"])["key"] + (i >= correct)) % 3
        await chat.tap(ILYA, f"answer:{row['token']}:{choice}")
    summary = f"⚡ Блиц завершён · {correct}/5 верно · {correct * 5} XP"
    assert summary in chat.text
    await chat.tap(ILYA, "stats")
    assert summary in chat.text


async def test_review_shows_only_own_mistakes(chat):
    row = chat.quiz.issue(ILYA, "day")[0]
    chat.answer(ILYA, row, right=False)
    await chat.tap(TIMUR, "errors")
    assert "Ошибок пока нет" in chat.text
    await chat.tap(ILYA, "errors")
    assert json.loads(row["body"])["note"] in chat.text


async def test_leaderboard_shares_places(chat):
    for uid in (ILYA, TIMUR):
        chat.answer(uid, chat.quiz.issue(uid, "day")[0])
    await chat.tap(ILYA, "leaders")
    assert chat.text.count("🥇") == 2
    assert "Твоё место · 1" in chat.text


async def test_teacher_previews_bank(chat):
    await chat.tap(TEACHER, "preview")
    await chat.click(TEACHER, "1.1", "Следующий")
    assert "1.1 · 2/30" in chat.text


# Рассылка


async def test_delivery_at_ten_local_time_once_a_day(chat):
    chat.quiz.set_zone(TIMUR, "Asia/Yakutsk")
    chat.time = MONDAY + DAY - 6 * HOUR - 60_000
    await chat.bot.tick()
    assert not chat.calls
    chat.time += 60_000
    await chat.bot.tick()
    assert [c["chat_id"] for c in chat.calls] == [TIMUR]
    chat.time = MONDAY + DAY
    await chat.bot.tick()
    chat.restart()
    await chat.bot.tick()
    assert [c["chat_id"] for c in chat.calls] == [TIMUR, ILYA]
    chat.time += 12 * HOUR
    await chat.bot.tick()
    assert len(chat.calls) == 2


async def test_late_first_start_sends_nothing_today(empty_db):
    from conftest import Chat

    empty_db.set("owner", TEACHER)
    empty_db.set("quiz_started", MONDAY + HOUR)
    empty_db.run("INSERT INTO people(id,alias,step) VALUES(1,'Илья',0)")
    chat = Chat(empty_db)
    chat.time = MONDAY + 2 * HOUR
    await chat.bot.tick()
    assert not chat.calls
    chat.time = MONDAY + DAY
    await chat.bot.tick()
    assert len(chat.calls) == 1


async def test_failed_delivery_retries_same_question(chat):
    chat.db.run("DELETE FROM people WHERE id=2")
    chat.fail = lambda method, payload: TelegramError()
    await chat.bot.tick()
    chat.fail = lambda method, payload: None
    await chat.bot.tick()
    assert len(chat.calls) == 1, "повтор не раньше чем через минуту"
    chat.time += 61_000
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


async def test_delivery_resumes_after_unblocking(chat):
    chat.fail = lambda method, payload: TelegramError(403) if payload.get("chat_id") == ILYA else None
    await chat.bot.tick()
    chat.fail = lambda method, payload: None
    chat.time += DAY
    chat.calls.clear()
    await chat.bot.tick()
    assert [c["chat_id"] for c in chat.calls] == [TIMUR]
    await chat.say(ILYA, "/start")
    await chat.bot.tick()
    assert "Вопрос дня" in chat.sent(ILYA)[-1]


# Часовые пояса


async def test_zone_menu(chat):
    await chat.tap(ILYA, "zone")
    cities = [b for b in chat.buttons() if b["callback_data"].startswith("city:")]
    assert [b["text"].rsplit("+")[-1] for b in cities] == [str(h) for h in range(2, 13)]
    await chat.click(ILYA, "Камчатка")
    assert chat.quiz.local(ILYA).time == "19:00"
    await chat.say(ILYA, "/tz Europe/Paris")
    assert chat.quiz.local(ILYA).zone == "Asia/Kamchatka"
    await chat.say(ILYA, "/tz UTC+3")
    assert chat.quiz.local(ILYA).zone == "Europe/Moscow"


def test_zone_change_gives_no_second_question(chat):
    row = chat.quiz.issue(ILYA, "day")[0]
    chat.answer(ILYA, row)
    assert chat.quiz.set_zone(ILYA, "Asia/Kamchatka") is True
    chat.time = ms("2027-01-04T13:00:00Z")  # на Камчатке уже вторник
    assert chat.quiz.issue(ILYA, "day")[0]["token"] == row["token"]
    chat.time = ms("2027-01-04T21:00:00Z")
    assert chat.quiz.local(ILYA).zone == "Asia/Kamchatka"
    assert chat.answer(ILYA, chat.quiz.issue(ILYA, "day")[0])[0]["streak"] == 2


def test_legacy_zones_are_migrated_once(chat):
    chat.db.run(
        "INSERT INTO prefs(person,zone,pending,until_day,muted) VALUES(1,'Asia/Dubai','Asia/Kolkata','2027-01-04',1)"
    )
    chat.db.run("DELETE FROM settings WHERE k='zones_ru_v1'")
    chat.restart()
    prefs = chat.quiz.prefs(ILYA)
    assert (prefs.zone, prefs.pending, prefs.muted) == ("Europe/Samara", "Europe/Moscow", 1)


# Благодарности


async def test_thanks_once_per_pair_per_month(chat):
    async def thanks(actor, to, group=GROUP, **reply):
        await chat.say(actor, "/thanks@CourseBot", chat=group, reply_to_message={"from": {"id": to}, **reply})

    count = lambda: chat.db.scalar("SELECT count(*) FROM gratitude")  # noqa: E731
    await thanks(ILYA, ILYA)
    await thanks(ILYA, NEWCOMER)
    await thanks(ILYA, TIMUR, group=-200)
    await thanks(ILYA, TIMUR, sender_chat={"id": 1})
    assert count() == 0
    await thanks(ILYA, TIMUR)
    await thanks(ILYA, TIMUR)
    assert count() == 1
    chat.time += 31 * DAY
    await thanks(ILYA, TIMUR)
    assert count() == 2
    assert chat.total(TIMUR) == 50, "XP только за номинацию прошлого месяца"
