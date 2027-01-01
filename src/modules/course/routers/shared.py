from aiogram import Router
from aiogram.types import CallbackQuery

from modules.course.filters import Action, Args, is_member
from modules.course.program import course
from modules.course.request import Request
from modules.course.screens.award import honors_screen, leaders_screen, rules_screen
from modules.course.screens.board import board_screen, peers_screen


router = Router(name="shared")
router.callback_query.filter(is_member)


@router.callback_query(Action("map"))
async def open_board(_: CallbackQuery, request: Request) -> None:
    async with request.sessions.begin() as session:
        screen = await board_screen(session)
    await request.reply(screen)


@router.callback_query(Action("peers"))
async def open_peers(_: CallbackQuery, request: Request, args: Args) -> None:
    step = args.number(0)
    if step is None or not course.has_step(step):
        await request.reply_stale()
        return
    async with request.sessions.begin() as session:
        screen = await peers_screen(session=session, step=step, page=args.number(1))
    await request.reply(screen)


@router.callback_query(Action("leaders"))
async def open_leaders(_: CallbackQuery, request: Request, args: Args) -> None:
    mode = args.text(0) if args.text(0) in ("prev", "all") else "month"
    person_id = request.person.id if request.person else None
    async with request.sessions.begin() as session:
        screen = await leaders_screen(session=session, person_id=person_id, mode=mode, page=args.number(1), now=request.now)
    await request.reply(screen)


@router.callback_query(Action("honors"))
async def open_honors(_: CallbackQuery, request: Request, args: Args) -> None:
    if args.text(0) == "rules":
        await request.reply(rules_screen(for_teacher=request.is_teacher))
        return
    person_id = request.person.id if request.person else None
    username = (await request.bot.me()).username or ""
    async with request.sessions.begin() as session:
        screen = await honors_screen(
            session=session,
            person_id=person_id,
            prev=args.text(0) == "prev",
            username=username,
            now=request.now,
        )
    await request.reply(screen)
