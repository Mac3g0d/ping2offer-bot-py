from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from common.enum import SettingKey
from common.keyboard import HOME, btn
from common.text import clean
from modules.course.consts import MEDAL_LIMITS, SECTIONS
from modules.course.filters import Action, Args
from modules.course.forms import Forms
from modules.course.request import Request
from modules.course.schemas import Screen
from modules.course.screens.home import teacher_home
from modules.course.screens.medal import medal_screen, shelf_screen
from modules.course.screens.quiz import bank_question_screen, bank_screen
from modules.course.services import EarnedMedalService, JobService, MedalService, PersonService, SettingService


router = Router(name="teacher_menu")


@router.callback_query(Action("settings"))
async def open_settings(_: CallbackQuery, request: Request) -> None:
    async with request.sessions.begin() as session:
        group = await SettingService(session=session).text(SettingKey.GROUP)
    if group:
        text = f"Подключена группа {group}. Закрепи сообщение бота вручную."
        keyboard = [[btn(text="Обновить карту", data="refresh")], [btn(text="Отключить группу", data="detach")], HOME]
    else:
        text = (
            "Добавь бота в группу и отправь там от своего имени "
            f"/connect@{(await request.bot.me()).username}. Затем подтверди публикацию здесь."
        )
        keyboard = [HOME]
    text += "\n\nЕсли сообщение удалено, повтори команду в группе. Старый пост перестанет обновляться."
    await request.reply(Screen(text, keyboard))


@router.callback_query(Action("link"))
async def link_group(_: CallbackQuery, request: Request, args: Args) -> None:
    form = request.form
    async with request.sessions.begin() as session:
        group = await SettingService(session=session).number(SettingKey.GROUP)
    shown = form is not None and form.state == Forms.link.state and (form["chat"], form["mid"]) == (args.number(0), args.number(1))
    if not form or not shown or group not in (0, form["chat"]):
        await request.reply_stale()
        return
    await request.publisher.publish(chat_id=form["chat"], thread_id=form["thread"])
    await request.reply(Screen("Карта отправлена. Закрепи её в группе вручную. В дальнейшем я буду редактировать этот пост."))


@router.callback_query(Action("detach"))
async def ask_detach(_: CallbackQuery, request: Request) -> None:
    async with request.sessions.begin() as session:
        settings = SettingService(session=session)
        group, post = await settings.text(SettingKey.GROUP), await settings.text(SettingKey.POST)
    text = "Прекратить обновления? Старое сообщение останется в группе. Удали его вручную при необходимости."
    await request.reply(Screen(text, [[btn(text="Отключить", data=f"unlink:{group}:{post}")], HOME]))


@router.callback_query(Action("unlink"))
async def detach(callback: CallbackQuery, request: Request, args: Args) -> None:
    """Согласие на показ должностей относилось к отключённой группе."""
    async with request.publisher.lock, request.sessions.begin() as session:
        settings = SettingService(session=session)
        shown = (await settings.text(SettingKey.GROUP), await settings.text(SettingKey.POST))
        valid = shown == (args.text(0), args.text(1))
        if valid:
            await settings.put(key=SettingKey.GROUP, value="")
            await settings.put(key=SettingKey.POST, value="")
            await JobService(session=session).hide_all()
    if valid:
        await open_settings(callback, request)
    else:
        await request.reply_stale()


@router.callback_query(Action("refresh"))
async def refresh(callback: CallbackQuery, request: Request) -> None:
    async with request.sessions.begin() as session:
        await SettingService(session=session).mark_board_dirty()
    await request.publisher.sync()
    await open_settings(callback, request)


@router.callback_query(Action("new"))
async def ask_new_medal(_: CallbackQuery, request: Request) -> None:
    await request.open_form(Forms.new_medal)
    text = (
        "Отправь одним сообщением три поля через вертикальную черту.\n\n"
        "Тема | Название медали | Условие получения\n\n"
        "Пример\nDNS | Именной сервер | Настроить локальную зону и проверить ответ."
    )
    await request.reply(Screen(text))


@router.message(Forms.new_medal, F.text)
async def add_medal(message: Message, request: Request) -> None:
    fields = [clean(field) for field in (message.text or "").split("|")]
    valid = len(fields) == len(MEDAL_LIMITS) and all(f and len(f) <= limit for f, limit in zip(fields, MEDAL_LIMITS, strict=True))
    added = False
    if valid:
        topic, title, task = fields
        async with request.sessions.begin() as session:
            added = await MedalService(session=session).add(topic=topic, title=title, task=task)
    if added:
        await request.context.clear()
        text = f"Добавлена медаль «{fields[1]}». Она появилась у всех в коллекции."
    else:
        text = "Нужны три поля через | . Тема должна быть новой. Лимиты — 26, 35 и 360 знаков. Попробуй ещё раз."
    await request.reply(Screen(text))


@router.callback_query(Action("shelf"))
async def open_shelf(_: CallbackQuery, request: Request, args: Args) -> None:
    """Ноль вместо ученика означает общий каталог."""
    uid = args.number(0)
    async with request.sessions.begin() as session:
        owner = await PersonService(session=session).by_telegram_id(uid)
        if uid == 0 or (owner and owner.step >= 0):
            title = f"🎖 Медали · {owner.alias}" if owner else "🎖 Каталог медалей"
            screen = await shelf_screen(session=session, owner=owner, title=title, page=args.number(1), own=False)
        else:
            screen = None
    await (request.reply(screen) if screen else request.reply_stale())


@router.callback_query(Action("item"))
async def open_medal(_: CallbackQuery, request: Request, args: Args) -> None:
    uid = args.number(0)
    async with request.sessions.begin() as session:
        owner = await PersonService(session=session).by_telegram_id(uid)
        medal = await MedalService(session=session).get_one_or_none(id=args.uuid(1))
        if medal and (uid == 0 or (owner and owner.step >= 0)):
            earned = await EarnedMedalService(session=session).find(person_id=owner.id, medal_id=medal.id) if owner else None
            actions = [[btn(text=f"Выдать медаль ученику {owner.alias}", data=f"give:{uid}:{medal.id}")]] if owner and not earned else []
            screen = await medal_screen(session=session, medal=medal, earned=earned, owner=owner, actions=actions)
        else:
            screen = None
    await (request.reply(screen) if screen else request.reply_stale())


@router.callback_query(Action("preview"))
async def open_bank(_: CallbackQuery, request: Request, args: Args) -> None:
    section = args.number(0)
    if section is None or not 0 <= section < len(SECTIONS):
        await request.reply(bank_screen())
        return
    screen = bank_question_screen(section=section, index=args.number(1) or 0)
    if not screen:
        async with request.sessions.begin() as session:
            screen = await teacher_home(session)
    await request.reply(screen)
