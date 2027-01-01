from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from common.clock import calendar
from common.keyboard import AWARDS_BUTTON, HOME, Row, btn, paged
from modules.course.models import EarnedMedal, Medal, Person
from modules.course.schemas import Screen
from modules.course.services import BadgeService, EarnedMedalService, PreferencesService


async def shelf_screen(*, session: AsyncSession, owner: Person | None, title: str, page: int | None, own: bool) -> Screen:
    """Без owner — общий каталог."""
    medals = await EarnedMedalService(session=session).collection(owner.id if owner else None)
    chat = owner.telegram_id if owner else 0
    text, rows = [title], []
    for medal, earned in medals:
        mark = "" if not owner else "✅ " if earned else "🔒 "
        rows.append([btn(text=f"{mark}{medal.topic} · {medal.title}", data=f"item:{chat}:{medal.id}")])
    if owner:
        text.append(f"Собрано {sum(earned is not None for _, earned in medals)} из {len(medals)}")
        text += await BadgeService(session=session).titles(owner.id)
    keyboard = paged(rows=rows, page=page, prefix=f"shelf:{chat}:")
    if own:
        keyboard.insert(-1, [AWARDS_BUTTON])
    return Screen("\n".join(text), keyboard)


async def medal_screen(
    *,
    session: AsyncSession,
    medal: Medal,
    earned: EarnedMedal | None,
    owner: Person | None,
    actions: Sequence[Row],
) -> Screen:
    """Дата получения — в поясе ученика."""
    text = f"{medal.topic} · {medal.title}\n\n{medal.task}"
    if earned:
        zone = (await PreferencesService(session=session).current(earned.person_id)).zone
        received = calendar(ms=int(earned.created_at.timestamp() * 1000), zone=zone)
        text += f"\n\n✅ Получена {received.day}"
    chat = owner.telegram_id if owner else 0
    return Screen(text, [*actions, [btn(text="К коллекции", data=f"shelf:{chat}:0")], HOME])
