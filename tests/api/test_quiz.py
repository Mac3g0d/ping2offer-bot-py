import pytest

from tests.constants import ILYA, TEACHER, TIMUR


async def test_question_screen_and_receipt(chat, ilya, quiz, total):
    await chat.say(ILYA, "/start")
    await chat.click(ILYA, "Вопрос дня")
    row = quiz.issue(ilya.id, "day")[0]
    question = row.body
    action = f"answer:{row.token}:{question['key']}"
    await chat.tap(ILYA, action)
    assert "✅ Верно!" in chat.text
    assert question["note"] in chat.text
    await chat.tap(ILYA, action)
    assert "уже учтён" in chat.text
    assert question["note"] not in chat.text
    assert total(ilya) == 10


@pytest.mark.parametrize("correct", [0, 3, 5])
async def test_blitz_summary(chat, correct, ilya, quiz):
    for i, row in enumerate(quiz.issue(ilya.id, "week")):
        choice = (row.body["key"] + (i >= correct)) % 3
        await chat.tap(ILYA, f"answer:{row.token}:{choice}")
    summary = f"⚡ Блиц завершён · {correct}/5 верно · {correct * 5} XP"
    assert summary in chat.text
    await chat.tap(ILYA, "stats")
    assert summary in chat.text


async def test_review_shows_only_own_mistakes(chat, ilya, quiz, answer):
    row = quiz.issue(ilya.id, "day")[0]
    answer(ilya, row, right=False)
    await chat.tap(TIMUR, "errors")
    assert "Ошибок пока нет" in chat.text
    await chat.tap(ILYA, "errors")
    assert row.body["note"] in chat.text


async def test_leaderboard_shares_places(chat, ilya, timur, quiz, answer):
    for person in (ilya, timur):
        answer(person, quiz.issue(person.id, "day")[0])
    await chat.tap(ILYA, "leaders")
    assert chat.text.count("🥇") == 2
    assert "Твоё место · 1" in chat.text


async def test_teacher_previews_bank(chat):
    await chat.tap(TEACHER, "preview")
    await chat.click(TEACHER, "1.1", "Следующий")
    assert "1.1 · 2/30" in chat.text
