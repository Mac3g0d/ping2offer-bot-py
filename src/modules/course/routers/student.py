from aiogram import Router
from aiogram.types import CallbackQuery

from common.enum import SettingKey
from common.keyboard import HOME, btn
from modules.course.consts import FINAL_RANK
from modules.course.filters import Action, Args
from modules.course.models import Medal
from modules.course.program import course
from modules.course.request import Request
from modules.course.schemas import Screen
from modules.course.screens.home import student_home
from modules.course.screens.medal import medal_screen, shelf_screen
from modules.course.services import EarnedMedalService, JobService, MedalService, SettingService


router = Router(name="profile")


@router.callback_query(Action("path"))
async def open_path(_: CallbackQuery, request: Request) -> None:
    step = request.student.step
    titles = [f"{stage.code} · {course.rank(i)}" for i, stage in enumerate(course.stages)]
    titles += [f"Собеседования · {FINAL_RANK}", f"{course.rank(course.employed)} · Трудоустройство"]
    rows = [("✓ " if step > i else "▶ " if step == i else "") + title for i, title in enumerate(titles)]
    note = "Ранг зависит только от твоего этапа. Срок обучения и медали на него не влияют."
    await request.reply(Screen("\n".join(["Мой путь", "", *rows, "", "▶ Текущий этап   ✓ Пройдено", note])))


@router.callback_query(Action("visibility"))
async def toggle_job(_: CallbackQuery, request: Request, args: Args) -> None:
    async with request.sessions.begin() as session:
        job = await JobService(session=session).toggle(person_id=request.student.id, token=args.text(0))
    if not job:
        await request.reply_stale()
        return
    if not await request.publisher.try_sync():
        text = "Настройка сохранена. Закреп пока не обновился. Бот повторит попытку."
    elif job.visible:
        text = "Должность добавлена на карту группы."
    else:
        text = "Должность скрыта от группы."
    await request.reply(Screen(text))


@router.callback_query(Action("shelf"))
async def open_shelf(_: CallbackQuery, request: Request, args: Args) -> None:
    async with request.sessions.begin() as session:
        if args.number(0) == request.uid:
            screen = await shelf_screen(
                session=session,
                owner=request.student,
                title="🎖 Мои медали",
                page=args.number(1),
                own=True,
            )
        else:
            screen = await student_home(session=session, request=request)
    await request.reply(screen)


@router.callback_query(Action("item"))
async def open_medal(_: CallbackQuery, request: Request, args: Args) -> None:
    async with request.sessions.begin() as session:
        medal = await MedalService(session=session).get_one_or_none(id=args.uuid(1))
        if args.number(0) != request.uid:
            screen = await student_home(session=session, request=request)
        elif not medal:
            screen = None
        else:
            earned = await EarnedMedalService(session=session).find(person_id=request.student.id, medal_id=medal.id)
            group = await SettingService(session=session).text(SettingKey.GROUP)
            shareable = earned and not earned.shared and group
            actions = [[btn(text="Поделиться медалью", data=f"share:{medal.id}")]] if shareable else []
            screen = await medal_screen(session=session, medal=medal, earned=earned, owner=request.student, actions=actions)
    await (request.reply(screen) if screen else request.reply_stale())


@router.callback_query(Action("share"))
async def ask_share(_: CallbackQuery, request: Request, args: Args) -> None:
    async with request.sessions.begin() as session:
        medal = await MedalService(session=session).get_one_or_none(id=args.uuid(0))
        group = await SettingService(session=session).text(SettingKey.GROUP)
        earned = await EarnedMedalService(session=session).find(person_id=request.student.id, medal_id=medal.id) if medal else None
    if not medal or not earned or earned.shared or not group:
        await request.reply_stale()
        return
    text = "Опубликовать в учебной группе?\n\n" + _announcement(request=request, medal=medal)
    await request.reply(Screen(text, [[btn(text="Поделиться с группой", data=f"post:{medal.id}:{group}")], HOME]))


@router.callback_query(Action("post"))
async def share(_: CallbackQuery, request: Request, args: Args) -> None:
    """Группа записана в кнопке: за время раздумий преподаватель мог подключить другую."""
    async with request.sessions.begin() as session:
        settings = SettingService(session=session)
        medal = await MedalService(session=session).get_one_or_none(id=args.uuid(0))
        group, thread = await settings.text(SettingKey.GROUP), await settings.number(SettingKey.THREAD)
        earned = await EarnedMedalService(session=session).find(person_id=request.student.id, medal_id=medal.id) if medal else None
    if not medal or not earned or earned.shared or not group or args.text(1) != group:
        await request.reply_stale()
        return
    await request.bot.send_message(int(group), _announcement(request=request, medal=medal), message_thread_id=thread or None)
    async with request.sessions.begin() as session:
        await EarnedMedalService(session=session).update({"shared": True}, item_id=earned.id)
    await request.reply(Screen("Достижение опубликовано."))


def _announcement(*, request: Request, medal: Medal) -> str:
    return f"🏅 {request.student.alias} получает медаль «{medal.title}»!\nПройдена тема {medal.topic}."
