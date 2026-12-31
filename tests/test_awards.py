from conftest import DAY, ILYA, TEACHER, TIMUR, ms


def kinds(chat, uid):
    return [r["kind"] for r in chat.quiz.awards.history(uid)]


async def test_month_closes_after_kaliningrad_midnight(chat):
    for uid in (ILYA, TIMUR):
        chat.answer(uid, chat.quiz.issue(uid, "day")[0])
        chat.quiz.record(uid, 0, 1, defense=True)
        chat.quiz.awards.confirm(uid, "2027-01", 2)
        chat.db.run("INSERT INTO gratitude VALUES(?,?,'2027-01')", 3 - uid, uid)
    assert chat.total(ILYA) == 10 + 40
    await chat.tap(ILYA, "honors:month")
    assert "Предварительные" in chat.text

    chat.time = ms("2027-01-31T21:59:59Z")
    assert chat.quiz.local(ILYA).month == "2027-02"
    assert kinds(chat, ILYA) == []
    chat.time = ms("2027-01-31T22:00:00Z")
    await chat.bot.tick()
    for uid in (ILYA, TIMUR):  # при равенстве награды получают оба
        assert kinds(chat, uid) == ["first", "help", "interviews", "leader", "progress"]
        assert chat.total(uid) == 230
        assert chat.monthly(uid) == 0
    await chat.tap(ILYA, "honors:prev")
    assert "Итоги месяца" in chat.text
    await chat.tap(ILYA, "awards:help:0")
    assert "январь 2027 г. · +50 XP" in chat.text


def test_missed_months_are_settled_after_downtime(chat):
    chat.quiz.awards.confirm(ILYA, "2027-01", 1)
    chat.time = ms("2027-04-10T12:00:00Z")
    chat.restart()
    chat.restart()
    assert kinds(chat, ILYA) == ["interviews"]
    assert chat.quiz.awards.cursor == "2027-04"
    assert not chat.quiz.awards.confirm(ILYA, "2027-01", 5), "закрытый месяц не меняется"


def test_accuracy_and_streak(chat):
    chat.time = ms("2027-02-01T10:00:00Z")
    for i in range(28):
        for uid in (ILYA, TIMUR):
            row = chat.quiz.issue(uid, "day")[0]
            chat.answer(uid, row, right=uid == ILYA or i >= 5)
        chat.time += DAY
    assert {"accuracy", "streak", "leader"} <= set(kinds(chat, ILYA))
    assert set(kinds(chat, TIMUR)) == {"streak"}


def test_four_perfect_blitzes(chat):
    for week in range(4):
        for uid in (ILYA, TIMUR):
            for row in chat.quiz.issue(uid, "week"):
                chat.answer(uid, row, right=uid == ILYA or week > 0)
        chat.time += 7 * DAY
    _, winners = chat.quiz.awards.results("2027-01")
    assert [w.person for w in winners if w.kind == "blitz"] == [ILYA]


async def test_corrections_are_not_defenses(chat):
    await chat.tap(TEACHER, "move:1:0:1:pass")
    await chat.tap(TEACHER, "move:1:1:0")
    await chat.tap(TEACHER, "move:1:2:1:pass")
    await chat.tap(TEACHER, "move:2:0:7")
    events = {(r["person"], r["event"]) for r in chat.db.all("SELECT * FROM milestones")}
    assert events == {(ILYA, "pass-0"), (ILYA, "first")}


async def test_teacher_confirms_interviews(chat):
    async def prepare(label):
        await chat.tap(TEACHER, "interviews:1")
        await chat.click(TEACHER, label)
        return chat.button("Подтвердить")

    count = lambda: chat.quiz.awards.interviews(ILYA, "2027-01")  # noqa: E731
    add = await prepare("Добавить")
    await chat.tap(ILYA, add)
    assert count() == 0
    await chat.tap(TEACHER, add)
    await chat.tap(TEACHER, add)
    assert count() == 1
    assert (chat.total(ILYA), chat.monthly(ILYA)) == (20, 0)
    await chat.tap(TEACHER, await prepare("Убрать"))
    assert count() == 0
    late = await prepare("Добавить")
    chat.time = ms("2027-02-01T04:00:00Z")
    await chat.tap(TEACHER, late)
    assert "устарело" in chat.text
    assert count() == 0
