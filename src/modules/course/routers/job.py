import re

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from common.keyboard import HOME, btn
from common.text import clean
from modules.course.consts import JOB_LIMIT
from modules.course.filters import Action, Args
from modules.course.forms import Forms
from modules.course.middlewares import TargetMiddleware
from modules.course.models import Person
from modules.course.program import course
from modules.course.request import Request
from modules.course.routers.roster import card_row
from modules.course.schemas import Screen
from modules.course.screens.home import teacher_home, visibility_row
from modules.course.services import JobService, PersonService


router = Router(name="job")
router.callback_query.middleware(TargetMiddleware())


async def _reply_home(request: Request) -> None:
    async with request.sessions.begin() as session:
        screen = await teacher_home(session)
    await request.reply(screen)


@router.callback_query(Action("job"))
async def ask_title(_: CallbackQuery, request: Request, target: Person) -> None:
    if target.step != course.employed:
        await _reply_home(request)
        return
    await request.open_form(Forms.job, target=target.telegram_id, revision=target.revision)
    text = f"Укажи должность выпускника {target.alias} без названия компании. Например, Network Operations Engineer."
    await request.reply(Screen(text, [card_row(target.telegram_id), HOME]))


@router.message(Forms.job, F.text)
async def confirm_title(message: Message, request: Request) -> None:
    form, raw = request.form, (message.text or "").strip()
    async with request.sessions.begin() as session:
        target = await PersonService(session=session).by_telegram_id(form["target"] if form else None)
    if not form or not target or target.revision != form["revision"] or target.step != course.employed:
        await request.reply_stale()
        return
    title = clean(raw)
    forbidden = re.search(r"[@<>\r\n]|https?:", raw, re.IGNORECASE)
    if forbidden or len(title) > JOB_LIMIT or not any(c.isalpha() for c in title):
        await request.reply(Screen("Введи только должность одной строкой до 64 знаков, без ссылок и названия компании."))
        return
    uid = target.telegram_id
    nonce = await request.open_form(Forms.job_confirm, target=uid, revision=target.revision, title=title)
    text = f"{target.alias} · {title}\n\nУченик получит должность в личном профиле и сам решит, показывать ли её группе."
    await request.reply(Screen(text, [[btn(text="Сохранить должность", data=f"savejob:{uid}:{nonce}")], HOME]))


@router.callback_query(Action("savejob"))
async def save(_: CallbackQuery, request: Request, target: Person, args: Args) -> None:
    form, uid = request.form, target.telegram_id
    confirmed = form and form.confirms(state=Forms.job_confirm, nonce=args.text(1), target=uid, revision=target.revision)
    if not form or not confirmed or target.step != course.employed:
        await request.reply_stale()
        return
    async with request.sessions.begin() as session:
        job = await PersonService(session=session).set_job(person_id=target.id, title=form["title"])
    if not job:
        return
    text = f"🎓 Alumni\n💼 {job.title}\n\nДолжность скрыта от группы. Ты можешь показать её на карте и позже снова скрыть."
    notice = Screen(text, [visibility_row(job), HOME])
    await _report(request=request, target=target, notice=notice, text="Должность сохранена в личном профиле.")


@router.callback_query(Action("clearjob"))
async def ask_drop(_: CallbackQuery, request: Request, target: Person) -> None:
    async with request.sessions.begin() as session:
        job = await JobService(session=session).of(target.id)
    if not job:
        await request.reply_stale()
        return
    confirm = btn(text="Удалить должность", data=f"dropjob:{target.telegram_id}:{job.token}")
    text = f"Удалить должность из профиля {target.alias} и с карты группы?"
    await request.reply(Screen(text, [[confirm], card_row(target.telegram_id)]))


@router.callback_query(Action("dropjob"))
async def drop(_: CallbackQuery, request: Request, target: Person, args: Args) -> None:
    async with request.sessions.begin() as session:
        job = await JobService(session=session).of(target.id)
        valid = job is not None and job.token == args.text(1)
        if valid:
            await PersonService(session=session).set_job(person_id=target.id, title=None)
    if not valid:
        await request.reply_stale()
        return
    notice = Screen("Должность удалена из твоего профиля.")
    await _report(request=request, target=target, notice=notice, text="Должность удалена.")


async def _report(*, request: Request, target: Person, notice: Screen, text: str) -> None:
    if not await request.publisher.try_sync():
        text += " Закреп обновится позже."
    if not await request.notify(chat_id=target.telegram_id, screen=notice):
        text += " Уведомление не доставлено."
    await request.reply(Screen(text, [card_row(target.telegram_id), HOME]))
