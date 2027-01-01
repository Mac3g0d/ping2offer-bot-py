from aiogram import Router
from aiogram.types import CallbackQuery, Message

from modules.course.request import Request
from modules.course.screens.home import home_screen


router = Router(name="fallback")


@router.message()
@router.callback_query()
async def open_home(_: Message | CallbackQuery, request: Request) -> None:
    async with request.sessions.begin() as session:
        screen = await home_screen(session=session, request=request)
    await request.reply(screen)
