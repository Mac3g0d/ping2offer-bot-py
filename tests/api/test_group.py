import asyncio

import pytest

from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.methods import EditMessageText, SendMessage
from aiogram.test import BotTestEnvironment, UserActor

from common.enum import SettingKey
from modules.course.board import BoardPublisher
from modules.course.models import Person
from modules.course.services import PersonService, SettingService, ThanksService
from modules.course.telegram import Sessions
from tests.consts import (
    BOARD_POST,
    BOT_USERNAME,
    CHANNEL,
    DAY,
    GROUP,
    ILYA,
    MINUTE,
    MONDAY,
    NEWCOMER,
    OTHER_GROUP,
    STALE,
    STRANGER,
    SUPERGROUP,
    TEACHER,
    THANKS,
    TIMUR,
    TOPIC,
)
from tests.fixtures.database import FakeClock
from tests.fixtures.telegram import Click, Press, Sent


@pytest.mark.usefixtures("unpaired")
@pytest.mark.parametrize(
    ("text", "until", "owner"),
    [
        ("/start secret", MONDAY + MINUTE, TEACHER),
        ("/start wrong", MONDAY + MINUTE, 0),
        ("/start", MONDAY + MINUTE, 0),
        ("/start secret", MONDAY - MINUTE, 0),
    ],
    ids=["valid", "wrong code", "no code", "expired"],
)
async def test_teacher_pairing(
    teacher: UserActor,
    sessions: Sessions,
    text: str,
    until: int,
    owner: int,
) -> None:
    async with sessions.begin() as session:
        settings = SettingService(session=session)
        await settings.put(key=SettingKey.PAIR_CODE, value="secret")
        await settings.put(key=SettingKey.PAIR_UNTIL, value=until)

    await teacher.send(text)

    async with sessions.begin() as session:
        assert await SettingService(session=session).number(SettingKey.OWNER) == owner, "неверный преподаватель"


@pytest.mark.usefixtures("unpaired")
async def test_teacher_is_not_paired_in_group(bot_env: BotTestEnvironment, teacher: UserActor, sessions: Sessions) -> None:
    async with sessions.begin() as session:
        settings = SettingService(session=session)
        await settings.put(key=SettingKey.PAIR_CODE, value="secret")
        await settings.put(key=SettingKey.PAIR_UNTIL, value=MONDAY + MINUTE)

    await teacher.in_(GROUP).send("/start secret")

    bot_env.assert_unhandled()
    async with sessions.begin() as session:
        assert await SettingService(session=session).number(SettingKey.OWNER) == 0, "преподаватель привязан из группы"


@pytest.mark.usefixtures("unpaired")
async def test_group_connection_needs_private_confirmation(
    bot_env: BotTestEnvironment,
    teacher: UserActor,
    click: Click,
    sent: Sent,
    sessions: Sessions,
) -> None:
    async with sessions.begin() as session:
        await SettingService(session=session).put(key=SettingKey.OWNER, value=TEACHER)
    [topic] = bot_env.chat(GROUP).topics.values()
    await teacher.in_(GROUP, topic=topic).send(f"/connect@{BOT_USERNAME}")
    asked = sent(GROUP)

    await click(TEACHER, "Опубликовать карту")

    [post] = [call for call in bot_env.calls.all(SendMessage) if call.chat_id == GROUP]
    assert not asked, "карта отправлена без подтверждения"
    assert post.message_thread_id == topic.message_thread_id, "карта отправлена не в ту тему"
    async with sessions.begin() as session:
        assert await SettingService(session=session).number(SettingKey.GROUP) == GROUP, "группа не сохранена"


async def test_foreign_connect_is_ignored(bot_env: BotTestEnvironment) -> None:
    await bot_env.user(STRANGER).in_(GROUP).send(f"/connect@{BOT_USERNAME}")

    assert not bot_env.calls, "бот ответил постороннему"


async def test_connect_for_other_bot_is_ignored(bot_env: BotTestEnvironment, teacher: UserActor) -> None:
    await teacher.in_(GROUP).send("/connect@OtherBot")

    bot_env.assert_unhandled()
    assert not bot_env.calls, "бот ответил на чужую команду"


async def test_group_confirmation_expires(bot_env: BotTestEnvironment, click: Click, sent: Sent, clock: FakeClock) -> None:
    await bot_env.user(TEACHER).in_(GROUP).send("/connect")
    clock.time += 6 * MINUTE

    await click(TEACHER, "Опубликовать карту")

    assert STALE in bot_env.chat(TEACHER).messages[-1].text, "сработало устаревшее подтверждение"
    assert not sent(GROUP), "карта отправлена"


@pytest.mark.usefixtures("ilya")
async def test_board_failure_keeps_change(bot_env: BotTestEnvironment, press: Press, publisher: BoardPublisher) -> None:
    with bot_env.on(EditMessageText).raises(TelegramBadRequest, "chat not found"):
        await press(TEACHER, f"move:{ILYA}:0:1:pass")
    report = bot_env.chat(TEACHER).messages[-1].text
    bot_env.calls.clear()

    await publisher.sync()

    assert "карта не обновилась" in report, "преподаватель не узнал о сбое"
    assert len(bot_env.calls.all(EditMessageText)) == 1, "обновление карты не повторено"


async def test_unchanged_board_is_not_an_error(bot_env: BotTestEnvironment, publisher: BoardPublisher, sessions: Sessions) -> None:
    bot_env.on(EditMessageText).raises(TelegramBadRequest, "Bad Request: message is not modified")
    async with sessions.begin() as session:
        await SettingService(session=session).mark_board_dirty()

    await publisher.sync()

    async with sessions.begin() as session:
        assert not await SettingService(session=session).text(SettingKey.DIRTY), "карта осталась устаревшей"


async def test_change_during_update_is_not_lost(
    bot_env: BotTestEnvironment,
    publisher: BoardPublisher,
    ilya: Person,
    sessions: Sessions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original, changed = bot_env.session.make_request, asyncio.Event()

    async def change_while_sending(*args: object, **kwargs: object) -> object:
        if not changed.is_set():
            changed.set()
            async with sessions.begin() as session:
                await PersonService(session=session).rename(person_id=ilya.id, alias="Новая подпись")
        return await original(*args, **kwargs)

    async with sessions.begin() as session:
        await SettingService(session=session).mark_board_dirty()
    monkeypatch.setattr(bot_env.session, "make_request", change_while_sending)

    await publisher.sync()
    await publisher.sync()

    assert "Новая подпись" in (bot_env.calls.all(EditMessageText)[-1].text or ""), "изменение во время отправки потеряно"


async def test_detach_during_publication_is_refused(
    bot_env: BotTestEnvironment,
    press: Press,
    publication: asyncio.Task[None],
) -> None:
    await press(TEACHER, f"unlink:{GROUP}:")

    await publication
    assert STALE in bot_env.chat(TEACHER).messages[-1].text, "преподавателю сообщили об отключении, которого нет"


async def test_supergroup_gets_new_board(teacher: UserActor, sent: Sent, sessions: Sessions) -> None:
    await teacher.in_(GROUP).send(fields={"migrate_to_chat_id": SUPERGROUP})

    assert len(sent(SUPERGROUP)) == 1, "новая карта не отправлена"
    assert "супергруппу" in sent(TEACHER)[-1], "преподаватель не уведомлён"
    async with sessions.begin() as session:
        assert await SettingService(session=session).number(SettingKey.GROUP) == SUPERGROUP, "группа не обновлена"


async def test_supergroup_replaces_group_being_published(
    teacher: UserActor,
    sessions: Sessions,
    publication: asyncio.Task[None],
) -> None:
    await teacher.in_(GROUP).send(fields={"migrate_to_chat_id": SUPERGROUP})

    await publication
    async with sessions.begin() as session:
        assert await SettingService(session=session).number(SettingKey.GROUP) == SUPERGROUP, "публикация вернула прежнюю группу"


async def test_failed_supergroup_board_is_sent_later(
    teacher: UserActor,
    bot_env: BotTestEnvironment,
    sent: Sent,
    publisher: BoardPublisher,
) -> None:
    with bot_env.on(SendMessage, chat_id=SUPERGROUP).raises(TelegramNetworkError, "timeout"):
        await teacher.in_(GROUP).send(fields={"migrate_to_chat_id": SUPERGROUP})
    bot_env.calls.clear()

    await publisher.sync()

    assert not bot_env.calls.all(EditMessageText), "бот правит пост, которого нет в новой группе"
    assert len(sent(SUPERGROUP)) == 1, "новая карта не отправлена повторно"


async def test_foreign_group_migration_is_ignored(teacher: UserActor, sessions: Sessions) -> None:
    await teacher.in_(OTHER_GROUP).send(fields={"migrate_to_chat_id": SUPERGROUP})

    async with sessions.begin() as session:
        settings = SettingService(session=session)
        assert await settings.number(SettingKey.GROUP) == GROUP, "группа подменена"
        assert await settings.number(SettingKey.POST) == BOARD_POST, "пост сброшен"


@pytest.mark.usefixtures("ilya", "timur", "newcomer")
@pytest.mark.parametrize(
    ("helper", "chat_id", "count"),
    [
        (TIMUR, GROUP, 1),
        (ILYA, GROUP, 0),
        (NEWCOMER, GROUP, 0),
        (STRANGER, GROUP, 0),
        (TIMUR, OTHER_GROUP, 0),
    ],
    ids=["student", "self", "application", "stranger", "other group"],
)
async def test_thanks_are_counted_for_students(
    bot_env: BotTestEnvironment,
    sessions: Sessions,
    helper: int,
    chat_id: int,
    count: int,
) -> None:
    await bot_env.user(helper).in_(chat_id).send("Ответ", deliver=False)
    question = bot_env.chat(chat_id).messages[-1]

    await bot_env.user(ILYA).in_(chat_id).send(THANKS, reply_to=question)

    async with sessions.begin() as session:
        assert await ThanksService(session=session).count() == count, "неверное число благодарностей"


@pytest.mark.usefixtures("ilya", "timur")
async def test_thanks_from_channel_are_ignored(bot_env: BotTestEnvironment, student: UserActor, sessions: Sessions) -> None:
    await bot_env.user(TIMUR).in_(GROUP).send("Ответ", deliver=False)
    question = bot_env.chat(GROUP).messages[-1]

    await student.in_(GROUP).send(THANKS, reply_to=question, fields={"sender_chat": CHANNEL})

    bot_env.assert_unhandled()
    async with sessions.begin() as session:
        assert await ThanksService(session=session).count() == 0, "засчитано спасибо от имени канала"


@pytest.mark.usefixtures("ilya", "timur")
async def test_thanks_without_reply_in_topic_are_ignored(bot_env: BotTestEnvironment, student: UserActor, sessions: Sessions) -> None:
    await bot_env.user(TIMUR).in_(GROUP).send(fields={"forum_topic_created": TOPIC}, deliver=False)
    created = bot_env.chat(GROUP).messages[-1]

    await student.in_(GROUP).send(THANKS, reply_to=created)

    async with sessions.begin() as session:
        assert await ThanksService(session=session).count() == 0, "засчитано спасибо создателю темы"


@pytest.mark.usefixtures("ilya", "timur")
@pytest.mark.parametrize(("pause", "count"), [(0, 1), (31 * DAY, 2)])
async def test_thanks_once_per_pair_per_month(
    bot_env: BotTestEnvironment,
    clock: FakeClock,
    sessions: Sessions,
    pause: int,
    count: int,
) -> None:
    await bot_env.user(TIMUR).in_(GROUP).send("Ответ", deliver=False)
    question = bot_env.chat(GROUP).messages[-1]
    await bot_env.user(ILYA).in_(GROUP).send(THANKS, reply_to=question)
    clock.time += pause

    await bot_env.user(ILYA).in_(GROUP).send(THANKS, reply_to=question)

    async with sessions.begin() as session:
        assert await ThanksService(session=session).count() == count, "неверное число благодарностей"
