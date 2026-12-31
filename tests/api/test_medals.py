from tests.constants import GROUP, ILYA, TEACHER, TIMUR


async def test_medal_is_private_until_student_shares_it(chat, medal):
    await chat.tap(TEACHER, "shelf:1:0")
    await chat.click(TEACHER, "Wi-Fi", "Выдать медаль")
    grant = chat.button("Подтвердить выдачу")
    await chat.tap(TEACHER, grant)
    assert "Новая медаль" in chat.sent(ILYA)[-1]
    await chat.tap(TEACHER, grant)
    assert "уже выдана" in chat.text
    assert not chat.sent(GROUP)

    await chat.tap(TIMUR, f"share:{medal.id}")
    assert "устарело" in chat.text
    await chat.tap(ILYA, f"item:1:{medal.id}")
    await chat.click(ILYA, "Поделиться медалью")
    post = chat.button("Поделиться с группой")
    await chat.tap(ILYA, post)
    await chat.tap(ILYA, post)
    assert len(chat.sent(GROUP)) == 1
    assert "Илья получает медаль" in chat.sent(GROUP)[0]


async def test_students_cannot_open_other_collections(chat, timur, medal):
    chat.db.award(timur.id, medal.id)
    for data in ("shelf:2:0", f"item:2:{medal.id}", "shelf:0:0"):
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
    assert [m.title for m, _ in chat.db.collection(None) if m.topic == "DNS"] == ["Мастер имён"]


async def test_old_medal_buttons_are_stale(chat):
    """В сообщениях прежней версии медали обозначены номерами."""
    for uid, data in ((ILYA, "item:1:1"), (ILYA, "share:1"), (ILYA, "post:1:-100"), (TEACHER, "grant:1:1")):
        await chat.tap(uid, data)
        assert "устарело" in chat.text
