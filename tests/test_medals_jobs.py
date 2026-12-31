import pytest
from conftest import GROUP, ILYA, TEACHER, TIMUR


async def test_medal_is_private_until_student_shares_it(chat):
    await chat.tap(TEACHER, "shelf:1:0")
    await chat.click(TEACHER, "Wi-Fi", "Выдать медаль")
    grant = chat.button("Подтвердить выдачу")
    await chat.tap(TEACHER, grant)
    assert "Новая медаль" in chat.sent(ILYA)[-1]
    await chat.tap(TEACHER, grant)
    assert "уже выдана" in chat.text
    assert not chat.sent(GROUP)

    await chat.tap(TIMUR, "share:1")
    assert "устарело" in chat.text
    await chat.tap(ILYA, "item:1:1")
    await chat.click(ILYA, "Поделиться медалью")
    post = chat.button("Поделиться с группой")
    await chat.tap(ILYA, post)
    await chat.tap(ILYA, post)
    assert len(chat.sent(GROUP)) == 1
    assert "Илья получает медаль" in chat.sent(GROUP)[0]


async def test_students_cannot_open_other_collections(chat):
    chat.db.award(TIMUR, 1)
    for data in ("shelf:2:0", "item:2:1", "shelf:0:0"):
        await chat.tap(ILYA, data)
        assert "Текущий спринт" in chat.text


async def test_new_medal_form(chat):
    await chat.tap(TEACHER, "new")
    await chat.say(TEACHER, "DNS | Мастер имён")
    assert "Нужны три поля" in chat.text
    await chat.say(TEACHER, "DNS | Мастер имён | Настроить зону.")
    assert "Добавлена медаль" in chat.text
    await chat.tap(TEACHER, "new")
    await chat.say(TEACHER, "DNS | Другая | Тема занята.")
    assert "Тема должна быть новой" in chat.text
    assert chat.db.scalar("SELECT title FROM medals WHERE topic='DNS'") == "Мастер имён"


@pytest.fixture
async def graduate(chat, course):
    chat.db.move(ILYA, 0, course.employed)
    await chat.tap(TEACHER, "job:1")
    await chat.say(TEACHER, "Network Engineer")
    await chat.click(TEACHER, "Сохранить должность")
    return chat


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


async def test_changed_job_is_hidden_again(graduate):
    chat = graduate
    await chat.say(ILYA, "/start")
    await chat.click(ILYA, "Показать должность")
    await chat.tap(TEACHER, "job:1")
    await chat.say(TEACHER, "Architect")
    await chat.click(TEACHER, "Сохранить должность")
    assert "Architect" not in chat.db.board()
    assert chat.db.job(ILYA)["title"] == "Architect"


async def test_detaching_group_hides_jobs(graduate):
    chat = graduate
    chat.db.run("UPDATE jobs SET visible=1")
    await chat.tap(TEACHER, "detach")
    await chat.click(TEACHER, "Отключить")
    assert not chat.db.val("group")
    assert not chat.db.job(ILYA)["visible"]


async def test_teacher_removes_job(graduate):
    chat = graduate
    await chat.tap(TEACHER, "clearjob:1")
    await chat.click(TEACHER, "Удалить должность")
    assert chat.db.job(ILYA) is None


@pytest.mark.parametrize("title", ["https://example.com", "Engineer @company", "Две\nстроки", "123", "x" * 65])
async def test_job_title_rejects_contacts(chat, course, title):
    chat.db.move(ILYA, 0, course.employed)
    await chat.tap(TEACHER, "job:1")
    await chat.say(TEACHER, title)
    assert "Введи только должность" in chat.text
    assert chat.db.job(ILYA) is None
