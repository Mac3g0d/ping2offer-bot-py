from tests.constants import ILYA


async def test_zone_menu(chat, ilya, quiz):
    await chat.tap(ILYA, "zone")
    cities = [b for b in chat.buttons() if b["callback_data"].startswith("city:")]
    assert [b["text"].rsplit("+")[-1] for b in cities] == [str(h) for h in range(2, 13)]
    await chat.click(ILYA, "Камчатка")
    assert quiz.local(ilya.id).time == "19:00"
    await chat.say(ILYA, "/tz Europe/Paris")
    assert quiz.local(ilya.id).zone == "Asia/Kamchatka"
    await chat.say(ILYA, "/tz UTC+3")
    assert quiz.local(ilya.id).zone == "Europe/Moscow"
