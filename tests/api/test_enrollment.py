"""Заявки, этапы, подпись, удаление."""

import pytest

from ping2offer.models import Person
from ping2offer.telegram import TelegramError
from tests.constants import DAY, GROUP, ILYA, TEACHER

STUDENT = 202


async def test_application_shows_alias_before_saving(paired):
    paired.users[STUDENT] = {"first_name": "Сергей", "last_name": "Фамилия", "username": "Net_Student"}
    await paired.say(STUDENT, "/start")
    assert "@Net_Student" in paired.text
    assert "Фамилия" not in paired.text
    assert paired.db.count(Person) == 0
    apply = paired.button("Подать заявку")
    await paired.tap(STUDENT, apply)
    await paired.tap(STUDENT, apply)
    assert [p.alias for p in paired.db.people(pending=True)] == ["@Net_Student"]
    assert len(paired.sent(TEACHER)) == 1


async def test_alias_taken_between_preview_and_apply(paired):
    await paired.say(203, "/start")
    apply = paired.button("Подать заявку")
    await paired.say(204, "/start")
    await paired.click(204, "Подать заявку")
    await paired.tap(203, apply)
    assert "Илья (2)" in paired.text
    assert paired.db.count(Person) == 1
    await paired.click(203, "Подать заявку")
    assert paired.db.person(203).alias == "Илья (2)"


async def test_approval_and_defense_edit_the_same_post(chat):
    await chat.tap(TEACHER, "person:3")
    await chat.click(TEACHER, "Зачислить", "1.1", "Подтвердить")
    assert "Заявка принята!" in chat.sent(3)[0]
    await chat.click(TEACHER, "Карточка ученика", "Зачесть защиту 1.1")
    confirm = chat.button("Подтвердить")
    await chat.tap(TEACHER, confirm)
    await chat.tap(TEACHER, confirm)
    assert "устарело" in chat.text
    assert chat.db.person(3).step == 1
    assert "Новый ранг — IT Support Intern" in chat.sent(3)[-1]
    edits = [c for c in chat.calls if c["method"] == "editMessageText"]
    assert [e["message_id"] for e in edits] == [18, 18]
    assert not [c for c in chat.calls if c.get("chat_id") == GROUP and c["method"] == "sendMessage"]


async def test_full_path_to_employment(chat, course):
    for _ in range(course.employed):
        await chat.tap(TEACHER, "person:1")
        await chat.tap(TEACHER, chat.buttons()[0]["callback_data"])
        await chat.click(TEACHER, "Подтвердить")
    assert chat.db.person(ILYA).step == course.employed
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
    assert chat.db.person(ILYA).step == 0
    assert chat.db.val("group") == str(GROUP)


@pytest.mark.parametrize("data", ["", ":", "move", "set:1:0:99", "peers:x:y", "city:99", "answer:x:5", "item:1:abc"])
async def test_malformed_buttons_do_not_break_the_bot(chat, data):
    for uid in (ILYA, TEACHER):
        await chat.tap(uid, data)
        assert chat.calls[-1]["chat_id"] == uid
    assert chat.db.person(ILYA).step == 0


async def test_student_is_removed_even_if_board_is_unavailable(chat):
    chat.fail = lambda method, payload: TelegramError(400) if method == "editMessageText" else None
    await chat.tap(TEACHER, "person:1")
    await chat.click(TEACHER, "Удалить ученика", "Подтвердить удаление")
    assert chat.db.person(ILYA) is None
    assert "Запись удалена." in chat.text


async def test_rename_keeps_progress(chat, clock, ilya, medal):
    chat.db.award(ilya.id, medal.id)
    chat.users[ILYA] = {"username": "NetworkFox"}
    await chat.say(ILYA, "/start")
    await chat.click(ILYA, "Использовать имя")
    clock.time += DAY
    await chat.click(ILYA, "Обновить подпись")
    assert chat.db.person(ILYA).alias == "Илья", "форма устарела"
    await chat.say(ILYA, "/start")
    await chat.click(ILYA, "Использовать имя", "Обновить подпись")
    assert chat.db.person(ILYA).alias == "@NetworkFox"
    assert chat.db.medal_count(ilya.id) == 1
    assert "@NetworkFox" in chat.db.board()
