from typing import Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from common.clock import CITIES, zone_name
from common.keyboard import HOME, btn
from modules.course.schemas import Screen
from modules.course.services import PreferencesService


CITY_ROWS: Final = ((1, 0), (2, 3), (4,), (5,), (7, 8), (9, 10), (11,))
SHARED_OFFSET: Final = 7


async def zone_screen(*, session: AsyncSession, person_id: UUID, now: int) -> Screen:
    service = PreferencesService(session=session)
    today = await service.local(person_id=person_id, now=now)
    preferences = await service.current(person_id)
    active = next(hours for _, zone, hours in CITIES if zone == (preferences.pending or today.zone))
    keyboard = []
    for row in CITY_ROWS:
        buttons = []
        for i in row:
            city, _, hours = CITIES[i]
            name = "Новосибирск / Красноярск" if hours == SHARED_OFFSET else city
            buttons.append(btn(text=f"{'✓ ' if hours == active else ''}{name} · +{hours}", data=f"city:{i}"))
        keyboard.append(buttons)
    toggle = btn(text="Включить рассылку", data="on") if preferences.muted else btn(text="Отключить рассылку", data="off")
    note = "\nПосле полуночи — " + zone_name(preferences.pending) if preferences.pending else ""
    text = (
        f"🕙 {zone_name(today.zone)} · {today.time}{note}\n\n"
        "Выбери часовой пояс России. Число рядом с городом — смещение от UTC.\n"
        "Вопрос дня приходит в 10:00 по местному времени."
    )
    return Screen(text, [*keyboard, [toggle], HOME])
