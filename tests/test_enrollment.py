"""Привязка преподавателя, подключение группы, заявки, этапы."""

import pytest
from conftest import DAY, GROUP, ILYA, MONDAY, TEACHER

from ping2offer.telegram import TelegramError

STUDENT = 202


@pytest.fixture
def paired(fresh):
    fresh.db.set("owner", TEACHER)
    return fresh


async def test_only_fresh_code_in_private_chat_binds_teacher(fresh):
    db = fresh.db
    db.set("pair", "secret")
    db.set("until", MONDAY + 1000)
    await fresh.say(5, "/start wrong")
    await fresh.say(5, "/start secret", chat=GROUP)
    fresh.time += 2000
    await fresh.say(5, "/start secret")
    assert db.val("owner") is None
    fresh.time -= 2000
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


async def test_group_confirmation_expires(paired):
    await paired.say(TEACHER, "/connect", chat=GROUP)
    paired.time += 301_000
    await paired.click(TEACHER, "Опубликовать карту")
    assert "устарело" in paired.text
    assert not paired.db.val("group")


async def test_topic_is_remembered(paired):
    await paired.say(TEACHER, "/connect", chat=GROUP, is_topic_message=True, message_thread_id=12)
    await paired.click(TEACHER, "Опубликовать карту")
    post = next(c for c in paired.calls if c.get("chat_id") == GROUP)
    assert post["message_thread_id"] == 12


async def test_application_shows_alias_before_saving(paired):
    paired.users[STUDENT] = {"first_name": "Сергей", "last_name": "Фамилия", "username": "Net_Student"}
    await paired.say(STUDENT, "/start")
    assert "@Net_Student" in paired.text
    assert "Фамилия" not in paired.text
    assert not paired.db.all("SELECT * FROM people")
    apply = paired.button("Подать заявку")
    await paired.tap(STUDENT, apply)
    await paired.tap(STUDENT, apply)
    assert [r["alias"] for r in paired.db.all("SELECT alias FROM people")] == ["@Net_Student"]
    assert len(paired.sent(TEACHER)) == 1


async def test_alias_taken_between_preview_and_apply(paired):
    await paired.say(203, "/start")
    apply = paired.button("Подать заявку")
    await paired.say(204, "/start")
    await paired.click(204, "Подать заявку")
    await paired.tap(203, apply)
    assert "Илья (2)" in paired.text
    assert len(paired.db.all("SELECT * FROM people")) == 1
    await paired.click(203, "Подать заявку")
    assert paired.db.person(203)["alias"] == "Илья (2)"


async def test_approval_and_defense_edit_the_same_post(chat):
    await chat.tap(TEACHER, "person:3")
    await chat.click(TEACHER, "Зачислить", "1.1", "Подтвердить")
    assert "Заявка принята!" in chat.sent(3)[0]
    await chat.click(TEACHER, "Карточка ученика", "Зачесть защиту 1.1")
    confirm = chat.button("Подтвердить")
    await chat.tap(TEACHER, confirm)
    await chat.tap(TEACHER, confirm)
    assert "устарело" in chat.text
    assert chat.db.person(3)["step"] == 1
    assert "Новый ранг — IT Support Intern" in chat.sent(3)[-1]
    edits = [c for c in chat.calls if c["method"] == "editMessageText"]
    assert [e["message_id"] for e in edits] == [18, 18]
    assert not [c for c in chat.calls if c.get("chat_id") == GROUP and c["method"] == "sendMessage"]


async def test_full_path_to_employment(chat, course):
    for _ in range(course.employed):
        await chat.tap(TEACHER, "person:1")
        await chat.tap(TEACHER, chat.buttons()[0]["callback_data"])
        await chat.click(TEACHER, "Подтвердить")
    assert chat.db.person(ILYA)["step"] == course.employed
    assert "трудоустройством" in chat.sent(ILYA)[-1]
    await chat.tap(TEACHER, "person:1")
    assert "Зачесть" not in str(chat.buttons())


async def test_pending_student_sees_only_status(chat):
    for data in ("map", "leaders", "daily", "peers:0:0", "shelf:3:0", "blitz"):
        await chat.tap(3, data)
        assert "ждёт подтверждения" in chat.text
    await chat.click(3, "Отозвать заявку")
    assert chat.db.person(3) is None


async def test_student_cannot_use_teacher_actions(chat):
    for data in ("move:1:0:5:pass", "grant:1:1", "remove:2:0:0", "unlink:-100:18", "person:2", "preview:0:0"):
        await chat.tap(ILYA, data)
        assert "Текущий спринт" in chat.text
    assert chat.db.person(ILYA)["step"] == 0
    assert chat.db.val("group") == str(GROUP)


@pytest.mark.parametrize("data", ["", ":", "move", "set:1:0:99", "peers:x:y", "city:99", "answer:x:5", "item:1:abc"])
async def test_malformed_buttons_do_not_break_the_bot(chat, data):
    for uid in (ILYA, TEACHER):
        await chat.tap(uid, data)
        assert chat.calls[-1]["chat_id"] == uid
    assert chat.db.person(ILYA)["step"] == 0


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


async def test_student_is_removed_even_if_board_is_unavailable(chat):
    chat.fail = lambda method, payload: TelegramError(400) if method == "editMessageText" else None
    await chat.tap(TEACHER, "person:1")
    await chat.click(TEACHER, "Удалить ученика", "Подтвердить удаление")
    assert chat.db.person(ILYA) is None
    assert "Запись удалена." in chat.text


async def test_supergroup_migration_republishes_board(chat):
    message = {"chat": {"id": GROUP, "type": "group"}, "message_id": 5, "migrate_to_chat_id": -1001}
    await chat.bot.handle({"message": message})
    assert chat.db.val("group") == "-1001"
    assert chat.calls[0]["chat_id"] == -1001
    assert chat.db.val("post") == "1"
    assert "супергруппу" in chat.sent(TEACHER)[-1]
    await chat.bot.handle({"message": {**message, "chat": {"id": -555, "type": "group"}}})
    assert chat.db.val("group") == "-1001"


async def test_rename_keeps_progress(chat):
    chat.db.award(ILYA, 1)
    chat.users[ILYA] = {"username": "NetworkFox"}
    await chat.say(ILYA, "/start")
    await chat.click(ILYA, "Использовать имя")
    chat.time += DAY
    await chat.click(ILYA, "Обновить подпись")
    assert chat.db.person(ILYA)["alias"] == "Илья", "форма устарела"
    await chat.say(ILYA, "/start")
    await chat.click(ILYA, "Использовать имя", "Обновить подпись")
    assert chat.db.person(ILYA)["alias"] == "@NetworkFox"
    assert chat.db.scalar("SELECT count(*) FROM earned WHERE person=1") == 1
    assert "@NetworkFox" in chat.db.board()
