from sqlalchemy.ext.asyncio import AsyncSession

from common.keyboard import HOME, arrows, btn
from common.text import chunks, clamp_page
from modules.course.program import course
from modules.course.schemas import Screen
from modules.course.services import BoardService


STEPS_IN_ROW = 4
NAMES_PAGE = 30


async def board_screen(session: AsyncSession) -> Screen:
    short = {course.interviews: "Собеседования", course.employed: "Работа"}
    buttons = [btn(text=short.get(step) or course.stages[step].code, data=f"peers:{step}:0") for step in range(course.employed + 1)]
    rows = [list(row) for row in chunks(items=buttons, size=STEPS_IN_ROW)]
    return Screen(await BoardService(session).text(), [*rows, HOME])


async def peers_screen(*, session: AsyncSession, step: int, page: int | None) -> Screen:
    pages = chunks(items=await BoardService(session).names(step), size=NAMES_PAGE)
    current = clamp_page(page=page, pages=len(pages))
    separator = "\n" if step == course.employed else ", "
    names = separator.join(pages[current]) if pages else "Пока никого."
    return Screen(
        f"{course.label(step)}\n{course.rank_line(step)}\n\n{names}",
        [*arrows(page=current, pages=len(pages), prefix=f"peers:{step}:"), [btn(text="Карта группы", data="map")], HOME],
    )
