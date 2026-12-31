import pytest

from tests.constants import ILYA, TEACHER


async def test_job_is_hidden_until_graduate_agrees(graduate):
    chat = graduate
    assert "Network Engineer" not in chat.db.board()
    await chat.say(ILYA, "/start")
    show = chat.button("Показать должность")
    await chat.tap(ILYA, show)
    assert "Илья — Network Engineer" in chat.db.board()
    await chat.tap(ILYA, show)
    assert "устарело" in chat.text
    await chat.say(ILYA, "/start")
    await chat.click(ILYA, "Скрыть должность")
    assert "Network Engineer" not in chat.db.board()


async def test_changed_job_is_hidden_again(graduate, alumnus):
    chat = graduate
    await chat.say(ILYA, "/start")
    await chat.click(ILYA, "Показать должность")
    await chat.tap(TEACHER, "job:1")
    await chat.say(TEACHER, "Architect")
    await chat.click(TEACHER, "Сохранить должность")
    assert "Architect" not in chat.db.board()
    assert chat.db.job(alumnus.id).title == "Architect"


async def test_detaching_group_hides_jobs(graduate, alumnus):
    chat = graduate
    chat.db.show_job(chat.db.job(alumnus.id), True)
    await chat.tap(TEACHER, "detach")
    await chat.click(TEACHER, "Отключить")
    assert not chat.db.val("group")
    assert not chat.db.job(alumnus.id).visible


async def test_teacher_removes_job(graduate, alumnus):
    chat = graduate
    await chat.tap(TEACHER, "clearjob:1")
    await chat.click(TEACHER, "Удалить должность")
    assert chat.db.job(alumnus.id) is None


@pytest.mark.parametrize("title", ["https://example.com", "Engineer @company", "Две\nстроки", "123", "x" * 65])
async def test_job_title_rejects_contacts(chat, alumnus, title):
    await chat.tap(TEACHER, "job:1")
    await chat.say(TEACHER, title)
    assert "Введи только должность" in chat.text
    assert chat.db.job(alumnus.id) is None
