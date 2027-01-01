import pytest

from aiogram.test import BotTestEnvironment

from common.text import tg_len
from tests.consts import (
    GROUP,
    ILYA,
    MALFORMED_BUTTONS,
    MESSAGE_LIMIT,
    NEWCOMER,
    PENDING_ACTIONS,
    STRANGER,
    STUDENT_HOME,
    STUDENT_SCREENS,
    TEACHER,
    TEACHER_ACTIONS,
    TEACHER_SCREENS,
    WAITING,
)
from tests.fixtures.random_actions import RandomActions
from tests.fixtures.telegram import Press, Sent


@pytest.mark.usefixtures("ilya", "timur")
@pytest.mark.parametrize(("data", "fragment"), STUDENT_SCREENS.items())
async def test_student_screen(bot_env: BotTestEnvironment, press: Press, data: str, fragment: str) -> None:
    await press(ILYA, data)

    assert fragment in bot_env.chat(ILYA).messages[-1].text, f"кнопка {data} открыла не тот экран"


@pytest.mark.usefixtures("ilya", "timur", "newcomer")
@pytest.mark.parametrize(("data", "fragment"), TEACHER_SCREENS.items())
async def test_teacher_screen(bot_env: BotTestEnvironment, press: Press, data: str, fragment: str) -> None:
    await press(TEACHER, data)

    assert fragment in bot_env.chat(TEACHER).messages[-1].text, f"кнопка {data} открыла не тот экран"


@pytest.mark.usefixtures("crowd", "ilya", "timur", "newcomer")
@pytest.mark.parametrize("data", [*STUDENT_SCREENS, "peers:0:1", "peers:9:99"])
async def test_screens_fit_large_group(bot_env: BotTestEnvironment, press: Press, data: str) -> None:
    await press(ILYA, data)

    assert tg_len(bot_env.chat(ILYA).messages[-1].text) <= MESSAGE_LIMIT, "экран не поместится в сообщение"


@pytest.mark.usefixtures("ilya")
@pytest.mark.parametrize("data", TEACHER_ACTIONS)
async def test_student_cannot_use_teacher_actions(bot_env: BotTestEnvironment, press: Press, data: str) -> None:
    await press(ILYA, data)

    assert STUDENT_HOME in bot_env.chat(ILYA).messages[-1].text, f"ученику доступно действие {data}"


@pytest.mark.usefixtures("newcomer")
@pytest.mark.parametrize("data", PENDING_ACTIONS)
async def test_application_sees_only_status(bot_env: BotTestEnvironment, press: Press, data: str) -> None:
    await press(NEWCOMER, data)

    assert WAITING in bot_env.chat(NEWCOMER).messages[-1].text, f"заявителю доступен экран {data}"


@pytest.mark.usefixtures("ilya")
@pytest.mark.parametrize("uid", [ILYA, TEACHER, STRANGER])
@pytest.mark.parametrize("data", MALFORMED_BUTTONS)
async def test_malformed_button_gets_an_answer(press: Press, sent: Sent, uid: int, data: str) -> None:
    await press(uid, data)

    assert len(sent(uid)) == 1, f"нет ответа на {data!r}"


@pytest.mark.usefixtures("ilya", "timur", "newcomer")
@pytest.mark.parametrize("seed", range(16))
async def test_random_actions_never_break_the_bot(
    bot_env: BotTestEnvironment,
    random_actions: RandomActions,
    sent: Sent,
    seed: int,
) -> None:
    """Сбои обработчиков ловит bot_env, нарушения ограничений Telegram — check_limits."""
    await random_actions(seed)

    assert not [text for text in sent(GROUP) if "Telegram ID" in text], "в группу ушёл Telegram ID"
