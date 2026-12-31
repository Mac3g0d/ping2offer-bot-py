from ping2offer.models import Thanks
from tests.constants import DAY, GROUP, ILYA, NEWCOMER, TIMUR


async def test_thanks_once_per_pair_per_month(chat, clock, timur, total):
    async def thanks(actor, to, group=GROUP, **reply):
        await chat.say(actor, "/thanks@CourseBot", chat=group, reply_to_message={"from": {"id": to}, **reply})

    await thanks(ILYA, ILYA)
    await thanks(ILYA, NEWCOMER)
    await thanks(ILYA, TIMUR, group=-200)
    await thanks(ILYA, TIMUR, sender_chat={"id": 1})
    assert chat.db.count(Thanks) == 0
    await thanks(ILYA, TIMUR)
    await thanks(ILYA, TIMUR)
    assert chat.db.count(Thanks) == 1
    clock.time += 31 * DAY
    await thanks(ILYA, TIMUR)
    assert chat.db.count(Thanks) == 2
    assert total(timur) == 50, "XP только за номинацию прошлого месяца"
