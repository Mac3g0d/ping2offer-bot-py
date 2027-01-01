import pytest

from aiogram.test import BotTestEnvironment

from modules.course.consts import BLITZ_SIZE, BLITZ_XP
from modules.course.models import Person
from modules.course.services import PreferencesService
from modules.course.telegram import Sessions
from tests.consts import ILYA, MONDAY, TIMUR
from tests.fixtures.quiz import Student
from tests.fixtures.telegram import Press


async def test_right_answer_is_explained(bot_env: BotTestEnvironment, press: Press, quiz: Student, ilya: Person) -> None:
    [question] = await quiz.questions(person=ilya)

    await press(ILYA, f"answer:{question.token}:{question.body['key']}")

    assert "✅ Верно!" in bot_env.chat(ILYA).messages[-1].text, "верный ответ не принят"
    assert question.body["note"] in bot_env.chat(ILYA).messages[-1].text, "нет пояснения"


async def test_repeated_answer_shows_receipt(bot_env: BotTestEnvironment, press: Press, quiz: Student, ilya: Person) -> None:
    question = await quiz.answer_daily(person=ilya)

    await press(ILYA, f"answer:{question.token}:0")

    assert "уже учтён" in bot_env.chat(ILYA).messages[-1].text, "повтор не распознан"
    assert question.body["note"] not in bot_env.chat(ILYA).messages[-1].text, "повторно показано пояснение"


@pytest.mark.parametrize("correct", [0, 3, BLITZ_SIZE])
async def test_blitz_summary(bot_env: BotTestEnvironment, press: Press, quiz: Student, ilya: Person, correct: int) -> None:
    await quiz.finish_blitz(person=ilya, correct=correct)

    await press(ILYA, "blitz")

    assert f"⚡ Блиц завершён · {correct}/{BLITZ_SIZE} верно · {correct * BLITZ_XP} XP" in bot_env.chat(ILYA).messages[-1].text, (
        "неверный итог блица"
    )


async def test_review_shows_own_mistake(bot_env: BotTestEnvironment, press: Press, quiz: Student, ilya: Person) -> None:
    question = await quiz.answer_daily(person=ilya, right=False)

    await press(ILYA, "errors")

    assert question.body["note"] in bot_env.chat(ILYA).messages[-1].text, "нет разбора ошибки"


@pytest.mark.usefixtures("timur")
async def test_review_hides_foreign_mistakes(bot_env: BotTestEnvironment, press: Press, quiz: Student, ilya: Person) -> None:
    await quiz.answer_daily(person=ilya, right=False)

    await press(TIMUR, "errors")

    assert "Ошибок пока нет" in bot_env.chat(TIMUR).messages[-1].text, "видны чужие ошибки"


async def test_leaderboard_shares_places(bot_env: BotTestEnvironment, press: Press, quiz: Student, ilya: Person, timur: Person) -> None:
    for person in (ilya, timur):
        await quiz.answer_daily(person=person)

    await press(ILYA, "leaders")

    assert "🥈" not in bot_env.chat(ILYA).messages[-1].text, "равный результат дал разные места"
    assert "Твоё место · 1" in bot_env.chat(ILYA).messages[-1].text, "нет места ученика"


@pytest.mark.usefixtures("ilya")
async def test_zone_menu_lists_all_offsets(bot_env: BotTestEnvironment, press: Press) -> None:
    await press(ILYA, "zone")

    markup = bot_env.chat(ILYA).messages[-1].reply_markup
    assert markup is not None, "нет кнопок с поясами"
    offsets = [b.text.rsplit("+")[-1] for row in markup.inline_keyboard for b in row if (b.callback_data or "").startswith("city:")]
    assert offsets == [str(hours) for hours in range(2, 13)], "не все пояса России"


@pytest.mark.parametrize(
    ("text", "zone"),
    [("/tz UTC+12", "Asia/Kamchatka"), ("/tz Asia/Omsk", "Asia/Omsk"), ("/tz Europe/Paris", "Europe/Moscow")],
)
async def test_zone_command(bot_env: BotTestEnvironment, sessions: Sessions, ilya: Person, text: str, zone: str) -> None:
    await bot_env.user(ILYA).send(text)

    async with sessions.begin() as session:
        today = await PreferencesService(session=session).local(person_id=ilya.id, now=MONDAY)
    assert today.zone == zone, "неверный пояс"
