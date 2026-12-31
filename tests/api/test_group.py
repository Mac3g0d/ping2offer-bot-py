"""Привязка преподавателя, подключение группы, карта."""

from ping2offer.telegram import TelegramError
from tests.constants import GROUP, MONDAY, TEACHER


async def test_only_fresh_code_in_private_chat_binds_teacher(fresh, clock):
    db = fresh.db
    db.set("pair", "secret")
    db.set("until", MONDAY + 1000)
    await fresh.say(5, "/start wrong")
    await fresh.say(5, "/start secret", chat=GROUP)
    clock.time += 2000
    await fresh.say(5, "/start secret")
    assert db.val("owner") is None
    clock.time -= 2000
    await fresh.say(TEACHER, "/start secret")
    assert db.val("owner") == str(TEACHER)
    await fresh.say(5, "/start secret")
    assert db.val("owner") == str(TEACHER)


async def test_group_connection_needs_private_confirmation(paired):
    await paired.say(5, "/connect@CourseBot", chat=GROUP)
    assert not paired.calls
    await paired.say(TEACHER, "/connect@OtherBot", chat=GROUP)
    assert not paired.calls
    await paired.say(TEACHER, "/connect@CourseBot", chat=GROUP)
    assert paired.calls[-1]["chat_id"] == TEACHER
    assert not paired.db.val("group")
    await paired.click(TEACHER, "Опубликовать карту")
    assert paired.db.val("group") == str(GROUP)
    assert [c["chat_id"] for c in paired.calls if c["method"] == "sendMessage"] == [TEACHER, GROUP, TEACHER]


async def test_group_confirmation_expires(paired, clock):
    await paired.say(TEACHER, "/connect", chat=GROUP)
    clock.time += 301_000
    await paired.click(TEACHER, "Опубликовать карту")
    assert "устарело" in paired.text
    assert not paired.db.val("group")


async def test_topic_is_remembered(paired):
    await paired.say(TEACHER, "/connect", chat=GROUP, is_topic_message=True, message_thread_id=12)
    await paired.click(TEACHER, "Опубликовать карту")
    post = next(c for c in paired.calls if c.get("chat_id") == GROUP)
    assert post["message_thread_id"] == 12


async def test_board_failure_keeps_change_and_retries(chat):
    chat.fail = lambda method, payload: TelegramError(400) if method == "editMessageText" else None
    await chat.tap(TEACHER, "move:1:0:1:pass")
    assert "карта не обновилась" in chat.text
    assert chat.db.val("dirty") == "1"
    chat.fail = lambda method, payload: None
    await chat.bot.sync()
    assert chat.db.val("dirty") == "0"


async def test_unchanged_board_is_not_an_error(chat):
    chat.db.set("dirty", 1)
    chat.fail = lambda method, payload: TelegramError(400, unchanged=True)
    await chat.bot.sync()
    assert chat.db.val("dirty") == "0"


async def test_supergroup_migration_republishes_board(chat):
    message = {"chat": {"id": GROUP, "type": "group"}, "message_id": 5, "migrate_to_chat_id": -1001}
    await chat.bot.handle({"message": message})
    assert chat.db.val("group") == "-1001"
    assert chat.calls[0]["chat_id"] == -1001
    assert chat.db.val("post") == "1"
    assert "супергруппу" in chat.sent(TEACHER)[-1]
    await chat.bot.handle({"message": {**message, "chat": {"id": -555, "type": "group"}}})
    assert chat.db.val("group") == "-1001"
