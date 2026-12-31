from sqlalchemy import select

from ping2offer.models import Milestone
from tests.constants import ILYA, TEACHER, ms
from tests.factories import ThanksFactory


async def test_month_closes_after_kaliningrad_midnight(
    chat, clock, ilya, timur, quiz, awards, answer, total, monthly, kinds
):
    for person in (ilya, timur):
        answer(person, quiz.issue(person.id, "day")[0])
        quiz.record(person.id, 0, 1, defense=True)
        awards.confirm(person.id, "2027-01", 2)
    ThanksFactory.create_sync(actor_id=ilya.id, helper_id=timur.id)
    ThanksFactory.create_sync(actor_id=timur.id, helper_id=ilya.id)
    assert total(ilya) == 10 + 40
    await chat.tap(ILYA, "honors:month")
    assert "Предварительные" in chat.text

    clock.time = ms("2027-01-31T21:59:59Z")
    assert quiz.local(ilya.id).month == "2027-02"
    assert kinds(ilya.id) == []
    clock.time = ms("2027-01-31T22:00:00Z")
    await chat.bot.tick()
    for person in (ilya, timur):  # при равенстве награды получают оба
        assert kinds(person.id) == ["first", "help", "interviews", "leader", "progress"]
        assert total(person) == 230
        assert monthly(person) == 0
    await chat.tap(ILYA, "honors:prev")
    assert "Итоги месяца" in chat.text
    await chat.tap(ILYA, "awards:help:0")
    assert "январь 2027 г. · +50 XP" in chat.text


async def test_corrections_are_not_defenses(chat, ilya):
    await chat.tap(TEACHER, "move:1:0:1:pass")
    await chat.tap(TEACHER, "move:1:1:0")
    await chat.tap(TEACHER, "move:1:2:1:pass")
    await chat.tap(TEACHER, "move:2:0:7")
    with chat.db.tx() as session:
        events = {(m.person_id, m.event) for m in session.scalars(select(Milestone))}
    assert events == {(ilya.id, "pass-0"), (ilya.id, "first")}


async def test_teacher_confirms_interviews(chat, clock, ilya, awards, total, monthly):
    async def prepare(label):
        await chat.tap(TEACHER, "interviews:1")
        await chat.click(TEACHER, label)
        return chat.button("Подтвердить")

    add = await prepare("Добавить")
    await chat.tap(ILYA, add)
    assert awards.interviews(ilya.id, "2027-01") == 0
    await chat.tap(TEACHER, add)
    await chat.tap(TEACHER, add)
    assert awards.interviews(ilya.id, "2027-01") == 1
    assert (total(ilya), monthly(ilya)) == (20, 0)
    await chat.tap(TEACHER, await prepare("Убрать"))
    assert awards.interviews(ilya.id, "2027-01") == 0
    late = await prepare("Добавить")
    clock.time = ms("2027-02-01T04:00:00Z")
    await chat.tap(TEACHER, late)
    assert "устарело" in chat.text
    assert awards.interviews(ilya.id, "2027-01") == 0
