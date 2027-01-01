import pytest

from aiogram.methods import EditMessageText
from aiogram.test import BotTestEnvironment, UserActor

from modules.course.models import EarnedMedal, Job, Medal, Person
from modules.course.services import BoardService, EarnedMedalService, InterviewService, JobService, MedalService
from modules.course.telegram import Sessions
from tests.consts import (
    BAD_JOB_TITLES,
    DEFENSE_MOVE,
    GROUP,
    HOUR,
    ILYA,
    JANUARY,
    JANUARY_CLOSED,
    JANUARY_FIRST_AFTERNOON,
    JANUARY_SECOND,
    KAMCHATKA_BUTTON,
    MANUAL_MOVE,
    STALE,
    STUDENT_HOME,
    TEACHER,
    TEACHER_HOME,
    TIMUR,
)
from tests.fixtures.database import FakeClock
from tests.fixtures.telegram import Click, Press, Sent


@pytest.mark.usefixtures("alumnus")
async def test_new_job_is_hidden(bot_env: BotTestEnvironment, press: Press, click: Click, sent: Sent, sessions: Sessions) -> None:
    await press(TEACHER, f"job:{ILYA}")
    await bot_env.user(TEACHER).send("Network Engineer")

    await click(TEACHER, "Сохранить должность")

    async with sessions.begin() as session:
        assert "Network Engineer" not in await BoardService(session).text(), "должность видна без согласия"
    assert "Network Engineer" in sent(ILYA)[-1], "выпускник не узнал о должности"


async def test_graduate_shows_job_once(
    click: Click,
    bot_env: BotTestEnvironment,
    press: Press,
    hidden_job: Job,
    sessions: Sessions,
) -> None:
    await bot_env.user(ILYA).send("/start")
    show = await click(ILYA, "Показать должность")

    await press(ILYA, show)

    assert STALE in bot_env.chat(ILYA).messages[-1].text, "повторное нажатие не отклонено"
    async with sessions.begin() as session:
        assert f"Илья — {hidden_job.title}" in await BoardService(session).text(), "должности нет на карте"


async def test_graduate_hides_job(bot_env: BotTestEnvironment, click: Click, visible_job: Job, sessions: Sessions) -> None:
    await bot_env.user(ILYA).send("/start")

    await click(ILYA, "Скрыть должность")

    async with sessions.begin() as session:
        assert visible_job.title not in await BoardService(session).text(), "должность осталась на карте"


async def test_changed_job_is_hidden_again(
    bot_env: BotTestEnvironment,
    press: Press,
    click: Click,
    visible_job: Job,
    sessions: Sessions,
) -> None:
    await press(TEACHER, f"job:{ILYA}")
    await bot_env.user(TEACHER).send("Architect")

    await click(TEACHER, "Сохранить должность")

    async with sessions.begin() as session:
        job = await JobService(session=session).of(visible_job.person_id)
    assert job is not None, "должность пропала"
    assert job.title == "Architect", "должность не изменена"
    assert not job.visible, "новая должность видна без согласия"
    assert visible_job.title not in (bot_env.calls.all(EditMessageText)[-1].text or ""), "прежняя должность осталась на карте"


async def test_teacher_removes_job(press: Press, click: Click, hidden_job: Job, sessions: Sessions) -> None:
    await press(TEACHER, f"clearjob:{ILYA}")

    await click(TEACHER, "Удалить должность")

    async with sessions.begin() as session:
        assert await JobService(session=session).of(hidden_job.person_id) is None, "должность осталась"


@pytest.mark.usefixtures("alumnus")
@pytest.mark.parametrize("title", BAD_JOB_TITLES)
async def test_job_title_rejects_contacts(bot_env: BotTestEnvironment, press: Press, sessions: Sessions, title: str) -> None:
    await press(TEACHER, f"job:{ILYA}")

    await bot_env.user(TEACHER).send(title)

    assert "Введи только должность" in bot_env.chat(TEACHER).messages[-1].text, "принята неверная должность"
    async with sessions.begin() as session:
        assert await JobService(session=session).count() == 0, "должность сохранена"


async def test_detaching_group_hides_jobs(
    bot_env: BotTestEnvironment,
    press: Press,
    click: Click,
    visible_job: Job,
    sessions: Sessions,
) -> None:
    await press(TEACHER, "detach")

    await click(TEACHER, "Отключить")

    assert "Добавь бота в группу" in bot_env.chat(TEACHER).messages[-1].text, "группа не отключена"
    async with sessions.begin() as session:
        job = await JobService(session=session).of(visible_job.person_id)
    assert job is not None, "должность пропала"
    assert not job.visible, "согласие перешло на следующую группу"


@pytest.mark.usefixtures("ilya")
async def test_medal_is_granted_once_and_privately(
    bot_env: BotTestEnvironment,
    press: Press,
    click: Click,
    sent: Sent,
    medal: Medal,
) -> None:
    await press(TEACHER, f"item:{ILYA}:{medal.id}")
    await click(TEACHER, "Выдать медаль")
    grant = await click(TEACHER, "Подтвердить выдачу")

    await press(TEACHER, grant)

    assert "уже выдана" in bot_env.chat(TEACHER).messages[-1].text, "медаль выдана дважды"
    assert len(sent(ILYA)) == 1, "ученик уведомлён не один раз"
    assert not sent(GROUP), "медаль объявлена без согласия ученика"


@pytest.mark.usefixtures("earned_medal")
async def test_student_shares_medal_once(press: Press, click: Click, sent: Sent, medal: Medal) -> None:
    await press(ILYA, f"item:{ILYA}:{medal.id}")
    await click(ILYA, "Поделиться медалью")
    post = await click(ILYA, "Поделиться с группой")

    await press(ILYA, post)

    assert len(sent(GROUP)) == 1, "медаль объявлена не один раз"
    assert medal.title in sent(GROUP)[0], "объявлена другая медаль"


@pytest.mark.parametrize("uid", [ILYA, TEACHER])
async def test_medal_date_uses_student_zone(
    bot_env: BotTestEnvironment,
    press: Press,
    earned_medal: EarnedMedal,
    sessions: Sessions,
    uid: int,
) -> None:
    async with sessions.begin() as session:
        await EarnedMedalService(session=session).update({"created_at": JANUARY_FIRST_AFTERNOON}, item_id=earned_medal.id)
    await press(ILYA, KAMCHATKA_BUTTON)

    await press(uid, f"item:{ILYA}:{earned_medal.medal_id}")

    assert f"Получена {JANUARY_SECOND}" in bot_env.chat(uid).messages[-1].text, "дата не в поясе ученика"


@pytest.mark.usefixtures("earned_medal", "timur")
async def test_foreign_medal_cannot_be_shared(bot_env: BotTestEnvironment, press: Press, medal: Medal) -> None:
    await press(TIMUR, f"share:{medal.id}")

    assert STALE in bot_env.chat(TIMUR).messages[-1].text, "можно поделиться чужой медалью"


@pytest.mark.usefixtures("earned_medal", "timur")
@pytest.mark.parametrize("data", ["shelf:1:0", "item:1:{medal}", "shelf:0:0"])
async def test_student_cannot_open_other_collection(bot_env: BotTestEnvironment, press: Press, medal: Medal, data: str) -> None:
    await press(TIMUR, data.format(medal=medal.id))

    assert STUDENT_HOME in bot_env.chat(TIMUR).messages[-1].text, "видна чужая коллекция"


@pytest.mark.parametrize(
    ("text", "reply"),
    [
        ("DNS | Мастер имён | Настроить зону.", "Добавлена медаль"),
        ("DNS | Мастер имён", "Нужны три поля"),
        ("📶 Wi-Fi | Другая | Тема занята.", "Тема должна быть новой"),
        ("x" * 27 + " | a | b", "Лимиты"),
    ],
)
async def test_new_medal_form(bot_env: BotTestEnvironment, press: Press, sessions: Sessions, text: str, reply: str) -> None:
    await press(TEACHER, "new")

    await bot_env.user(TEACHER).send(text)

    assert reply in bot_env.chat(TEACHER).messages[-1].text, "неверный ответ формы"
    async with sessions.begin() as session:
        added = await MedalService(session=session).exists(topic="DNS")
    assert added == (reply == "Добавлена медаль"), "каталог изменён неверно"


async def test_teacher_adds_interview(press: Press, click: Click, ilya: Person, sessions: Sessions) -> None:
    await press(TEACHER, f"interviews:{ILYA}")

    await click(TEACHER, "Добавить", "Подтвердить")

    async with sessions.begin() as session:
        saved = await InterviewService(session=session).monthly(person_id=ilya.id, month=JANUARY)
    assert saved == 1, "собеседование не сохранено"


async def test_teacher_removes_interview(press: Press, click: Click, ilya: Person, sessions: Sessions) -> None:
    await press(TEACHER, f"interviews:{ILYA}")
    await click(TEACHER, "Добавить", "Подтвердить", "Собеседования")

    await click(TEACHER, "Убрать", "Подтвердить")

    async with sessions.begin() as session:
        saved = await InterviewService(session=session).monthly(person_id=ilya.id, month=JANUARY)
    assert saved == 0, "собеседование осталось"


async def test_interview_confirmation_works_once(press: Press, click: Click, ilya: Person, sessions: Sessions) -> None:
    await press(TEACHER, f"interviews:{ILYA}")
    confirm = await click(TEACHER, "Добавить", "Подтвердить")

    await press(TEACHER, confirm)

    async with sessions.begin() as session:
        assert await InterviewService(session=session).total(ilya.id) == 1, "повторное нажатие засчитано"


async def test_student_cannot_confirm_interview(teacher: UserActor, press: Press, click: Click, ilya: Person, sessions: Sessions) -> None:
    await press(TEACHER, f"interviews:{ILYA}")
    await click(TEACHER, "Добавить")
    markup = teacher.chat.messages[-1].reply_markup
    assert markup is not None, "нет кнопки подтверждения"

    await press(ILYA, markup.inline_keyboard[0][0].callback_data or "")

    async with sessions.begin() as session:
        assert await InterviewService(session=session).total(ilya.id) == 0, "ученик подтвердил собеседование сам"


@pytest.mark.usefixtures("ilya")
async def test_interview_of_closed_month_is_rejected(
    teacher: UserActor,
    press: Press,
    click: Click,
    clock: FakeClock,
    sessions: Sessions,
) -> None:
    clock.time = JANUARY_CLOSED - 2 * HOUR
    await press(TEACHER, f"interviews:{ILYA}")
    await click(TEACHER, "Добавить")
    clock.time = JANUARY_CLOSED

    await click(TEACHER, "Подтвердить")

    assert STALE in teacher.chat.messages[-1].text, "принято собеседование закрытого месяца"
    async with sessions.begin() as session:
        assert await InterviewService(session=session).count() == 0, "собеседование сохранено"


@pytest.mark.usefixtures("alumnus")
@pytest.mark.parametrize("form", ["new", f"job:{ILYA}"])
async def test_command_closes_form(bot_env: BotTestEnvironment, press: Press, form: str) -> None:
    await press(TEACHER, form)

    await bot_env.user(TEACHER).send("/start")

    assert TEACHER_HOME in bot_env.chat(TEACHER).messages[-1].text, "команда принята за ввод в форму"


@pytest.mark.usefixtures("ilya")
@pytest.mark.parametrize(("data", "head"), [(DEFENSE_MOVE, "✓ Зачтено"), (MANUAL_MOVE, "Этап обновлён")], ids=["defense", "manual"])
async def test_only_defense_is_announced_as_passed(press: Press, sent: Sent, data: str, head: str) -> None:
    await press(TEACHER, data)

    assert sent(ILYA)[-1].startswith(head), "ученик получил неверное сообщение об этапе"
