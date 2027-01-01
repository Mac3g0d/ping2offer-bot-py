import secrets

from aiogram import Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import CallbackQuery, Message

from common.enum import SettingKey
from modules.course.filters import is_unpaired
from modules.course.request import Request
from modules.course.schemas import Screen
from modules.course.services import SettingService


router = Router(name="pairing")
router.message.filter(is_unpaired)
router.callback_query.filter(is_unpaired)


@router.message(CommandStart(deep_link=True, ignore_case=True))
async def pair_teacher(_: Message, request: Request, command: CommandObject) -> None:
    """Одноразовая привязка преподавателя кодом из консоли сервера."""
    async with request.sessions.begin() as session:
        settings = SettingService(session=session)
        code, until = await settings.text(SettingKey.PAIR_CODE), await settings.number(SettingKey.PAIR_UNTIL)
        given = (command.args or "").split()[0]
        paired = bool(code) and secrets.compare_digest(given.encode(), code.encode()) and request.now < until
        if paired:
            await settings.put(key=SettingKey.OWNER, value=request.uid)
            await settings.put(key=SettingKey.PAIR_CODE, value="")
            await settings.put(key=SettingKey.PAIR_UNTIL, value=0)
    if paired:
        await request.reply(Screen("Готово. Это профиль преподавателя. Открой меню для настройки группы."))
    else:
        await reject(_, request)


@router.message()
@router.callback_query()
async def reject(_: Message | CallbackQuery, request: Request) -> None:
    await request.reply(Screen("Преподаватель ещё не завершил настройку бота.", []))
