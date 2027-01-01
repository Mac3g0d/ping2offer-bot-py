import random

from collections.abc import Awaitable, Callable

import pytest

from aiogram.methods import SendMessage
from aiogram.test import BotTestEnvironment
from aiogram.types import InlineKeyboardMarkup

from modules.course.delivery import DailyDelivery
from tests.consts import (
    DAY,
    GROUP,
    HOUR,
    ILYA,
    NEWCOMER,
    RANDOM_ACTIONS,
    RANDOM_ARGUMENTS,
    RANDOM_STEPS,
    RANDOM_TEXTS,
    STRANGER,
    TEACHER,
    THANKS,
    TIMUR,
)
from tests.fixtures.database import FakeClock
from tests.fixtures.telegram import Press


type RandomActions = Callable[[int], Awaitable[None]]


@pytest.fixture
def random_actions(bot_env: BotTestEnvironment, press: Press, delivery: DailyDelivery, clock: FakeClock) -> RandomActions:
    """Случайные сообщения, кнопки и паузы. Одинаковый seed повторяет те же действия."""
    people = [TEACHER, ILYA, TIMUR, NEWCOMER, STRANGER]

    def seen(uid: int) -> list[str]:
        markups = [call.reply_markup for call in bot_env.calls.all(SendMessage) if call.chat_id == uid]
        rows = [row for markup in markups if isinstance(markup, InlineKeyboardMarkup) for row in markup.inline_keyboard]
        return ["home", *(button.callback_data for row in rows for button in row if button.callback_data)]

    async def execute(seed: int) -> None:
        rnd = random.Random(seed)
        for action in rnd.choices(list(RANDOM_ACTIONS), weights=list(RANDOM_ACTIONS.values()), k=RANDOM_STEPS):
            uid = rnd.choice(people)
            match action:
                case "say":
                    await bot_env.user(uid).send(rnd.choice(RANDOM_TEXTS))
                case "thank":
                    await bot_env.user(rnd.choice(people)).in_(GROUP).send("Ответ", deliver=False)
                    await bot_env.user(uid).in_(GROUP).send(THANKS, reply_to=bot_env.chat(GROUP).messages[-1])
                case "forge":
                    parts = rnd.choice(seen(rnd.choice(people))).split(":")
                    parts[rnd.randrange(len(parts))] = rnd.choice(RANDOM_ARGUMENTS)
                    await press(uid, ":".join(parts))
                case "wait":
                    clock.time += rnd.choice([HOUR, 5 * HOUR, DAY, 9 * DAY])
                    await delivery.run()
                case _:
                    await press(uid, rnd.choice(seen(uid)[-12:]))

    return execute
