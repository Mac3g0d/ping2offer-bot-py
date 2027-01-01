from aiogram import Router
from aiogram.filters import invert_f
from aiogram.types import CallbackQuery

from common.enum import SettingKey
from common.keyboard import HOME, btn
from modules.course.filters import Action, Args, is_teacher
from modules.course.forms import Forms
from modules.course.models import Person
from modules.course.request import Request
from modules.course.schemas import Screen
from modules.course.screens.home import identity_screen, student_home
from modules.course.services import PersonService, SettingService


router = Router(name="identity")
router.callback_query.filter(invert_f(is_teacher))


@router.callback_query(Action("rename"))
async def preview(_: CallbackQuery, request: Request) -> None:
    async with request.sessions.begin() as session:
        screen = await identity_screen(session=session, request=request)
    await request.reply(screen)


@router.callback_query(Action("withdraw"))
async def withdraw(_: CallbackQuery, request: Request) -> None:
    person = request.person
    async with request.sessions.begin() as session:
        if person and person.step < 0:
            await PersonService(session=session).delete(person.id)
            screen = Screen("Заявка отозвана.")
        else:
            screen = await student_home(session=session, request=request)
    await request.reply(screen)


@router.callback_query(Action("identity"))
async def save(_: CallbackQuery, request: Request, args: Args) -> None:
    """Если ник сменился или имя заняли после показа, предлагает новую подпись вместо сохранения."""
    person, form = request.person, request.form
    previous = person.alias if person else None
    async with request.sessions.begin() as session:
        service = PersonService(session=session)
        alias = await service.propose_alias(request.user)
        if not form or not form.confirms(state=Forms.identity, nonce=args.text(0), previous=previous) or alias == previous:
            screen = await student_home(session=session, request=request)
        elif alias != form["alias"]:
            screen = await identity_screen(session=session, request=request)
        elif person:
            await service.rename(person_id=person.id, alias=alias)
            screen = None
        else:
            await service.create(Person(telegram_id=request.uid, alias=alias))
            screen = None
    if screen:
        await request.reply(screen)
    elif person:
        synced = person.step < 0 or await request.publisher.try_sync()
        text = f"Подпись обновлена — {alias}." if synced else "Подпись сохранена. Бот повторит обновление карты позже."
        await request.reply(Screen(text))
    else:
        await _announce(request=request, alias=alias)


async def _announce(*, request: Request, alias: str) -> None:
    async with request.sessions.begin() as session:
        owner_id = await SettingService(session=session).number(SettingKey.OWNER)
    keyboard = [[btn(text="Проверить заявку", data=f"person:{request.uid}")], HOME]
    await request.notify(chat_id=owner_id, screen=Screen(f"Новая заявка: {alias}\nTelegram ID: {request.uid}", keyboard))
    await request.reply(Screen("Заявка отправлена. После подтверждения здесь появится профиль."))
