import pytest

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import EditMessageText
from aiogram.test import BotTestEnvironment
from sqlalchemy import select

from modules.course.models import EarnedMedal, Person
from modules.course.program import course
from modules.course.services import EarnedMedalService, PersonService
from modules.course.telegram import Sessions
from tests.consts import BOARD_POST, DAY, GROUP, ILYA, NEWCOMER, STALE, STRANGER, TEACHER
from tests.factories import PersonFactory
from tests.fixtures.database import FakeClock
from tests.fixtures.telegram import Click, Press, Sent


async def test_application_shows_alias_without_last_name(bot_env: BotTestEnvironment, sessions: Sessions) -> None:
    user = bot_env.user(STRANGER).user
    user.last_name, user.username = "Фамилия", "Net_Student"

    await bot_env.user(STRANGER).send("/start")

    assert "@Net_Student" in bot_env.chat(STRANGER).messages[-1].text, "нет будущей подписи"
    assert "Фамилия" not in bot_env.chat(STRANGER).messages[-1].text, "показана фамилия"
    async with sessions.begin() as session:
        assert await PersonService(session=session).count() == 0, "заявка создана до согласия"


async def test_repeated_apply_creates_one_application(
    click: Click,
    bot_env: BotTestEnvironment,
    press: Press,
    sent: Sent,
    sessions: Sessions,
) -> None:
    await bot_env.user(STRANGER).send("/start")
    apply = await click(STRANGER, "Подать заявку")

    await press(STRANGER, apply)

    async with sessions.begin() as session:
        assert len(await PersonService(session=session).pending()) == 1, "заявок больше одной"
    assert len(sent(TEACHER)) == 1, "преподаватель уведомлён не один раз"


async def test_alias_taken_after_preview_is_offered_again(bot_env: BotTestEnvironment, click: Click, sessions: Sessions) -> None:
    await bot_env.user(STRANGER).send("/start")
    await bot_env.user(STRANGER + 1).send("/start")
    await click(STRANGER + 1, "Подать заявку")

    await click(STRANGER, "Подать заявку")

    assert "Илья (2)" in bot_env.chat(STRANGER).messages[-1].text, "не предложена свободная подпись"
    async with sessions.begin() as session:
        assert await PersonService(session=session).count() == 1, "сохранена занятая подпись"


async def test_approval_notifies_student(press: Press, click: Click, sent: Sent, newcomer: Person) -> None:
    await press(TEACHER, f"person:{newcomer.telegram_id}")

    await click(TEACHER, "Зачислить", "1.1", "Подтвердить")

    assert "Заявка принята!" in sent(NEWCOMER)[-1], "ученик не уведомлён"


@pytest.mark.usefixtures("ilya")
async def test_repeated_defense_is_counted_once(
    bot_env: BotTestEnvironment,
    press: Press,
    click: Click,
    sent: Sent,
    sessions: Sessions,
) -> None:
    await press(TEACHER, f"person:{ILYA}")
    confirm = await click(TEACHER, "Зачесть защиту 1.1", "Подтвердить")

    await press(TEACHER, confirm)

    assert STALE in bot_env.chat(TEACHER).messages[-1].text, "повтор не отклонён"
    assert "Новый ранг — IT Support Intern" in sent(ILYA)[-1], "ученик не узнал о новом ранге"
    assert [edit.message_id for edit in bot_env.calls.all(EditMessageText)] == [BOARD_POST], "карта обновлена не один раз"
    assert not sent(GROUP), "в группу отправлен новый пост"
    async with sessions.begin() as session:
        person = await PersonService(session=session).by_telegram_id(ILYA)
        assert person is not None, "ученик пропал"
        assert person.step == 1, "этап изменён дважды"


@pytest.mark.parametrize("step", range(course.employed))
async def test_teacher_moves_student_through_every_step(
    press: Press,
    click: Click,
    person_factory: PersonFactory,
    sessions: Sessions,
    step: int,
) -> None:
    await person_factory.create_async(telegram_id=ILYA, step=step)
    await press(TEACHER, f"person:{ILYA}")

    await click(TEACHER, "", "Подтвердить")

    async with sessions.begin() as session:
        assert await session.scalar(select(Person.step)) == step + 1, "ученик не перешёл на следующий этап"


async def test_employment_is_congratulated(press: Press, click: Click, person_factory: PersonFactory, sent: Sent) -> None:
    await person_factory.create_async(telegram_id=ILYA, step=course.employed - 1)
    await press(TEACHER, f"person:{ILYA}")

    await click(TEACHER, "", "Подтвердить")

    assert "трудоустройством" in sent(ILYA)[-1], "нет поздравления"


@pytest.mark.usefixtures("newcomer")
async def test_application_can_be_withdrawn(bot_env: BotTestEnvironment, click: Click, sessions: Sessions) -> None:
    await bot_env.user(NEWCOMER).send("/start")

    await click(NEWCOMER, "Отозвать заявку")

    async with sessions.begin() as session:
        assert await PersonService(session=session).by_telegram_id(NEWCOMER) is None, "заявка осталась"


@pytest.mark.usefixtures("ilya")
async def test_student_is_removed_even_if_board_is_unavailable(
    bot_env: BotTestEnvironment,
    press: Press,
    click: Click,
    sessions: Sessions,
) -> None:
    bot_env.on(EditMessageText).raises(TelegramBadRequest, "chat not found")
    await press(TEACHER, f"person:{ILYA}")

    await click(TEACHER, "Удалить ученика", "Подтвердить удаление")

    assert "Запись удалена." in bot_env.chat(TEACHER).messages[-1].text, "нет подтверждения"
    async with sessions.begin() as session:
        assert await PersonService(session=session).by_telegram_id(ILYA) is None, "ученик не удалён"


async def test_rename_keeps_progress(bot_env: BotTestEnvironment, click: Click, earned_medal: EarnedMedal, sessions: Sessions) -> None:
    bot_env.user(ILYA).user.username = "NetworkFox"
    await bot_env.user(ILYA).send("/start")

    await click(ILYA, "Использовать имя", "Обновить подпись")

    async with sessions.begin() as session:
        person = (await session.scalars(select(Person))).one()
        assert person.alias == "@NetworkFox", "подпись не обновлена"
        assert await EarnedMedalService(session=session).exists(id=earned_medal.id), "медаль потеряна"
    assert "@NetworkFox" in (bot_env.calls.all(EditMessageText)[-1].text or ""), "карта не обновлена"


@pytest.mark.usefixtures("ilya")
async def test_rename_form_expires(bot_env: BotTestEnvironment, click: Click, clock: FakeClock, sessions: Sessions) -> None:
    bot_env.user(ILYA).user.username = "NetworkFox"
    await bot_env.user(ILYA).send("/start")
    await click(ILYA, "Использовать имя")
    clock.time += DAY

    await click(ILYA, "Обновить подпись")

    async with sessions.begin() as session:
        assert (await session.scalars(select(Person.alias))).one() == "Илья", "сработала устаревшая форма"
