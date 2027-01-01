from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import Message

from common.enum import SettingKey
from common.keyboard import HOME, btn
from modules.course.board import BoardPublisher
from modules.course.consts import LINK_TTL_SECONDS
from modules.course.forms import Forms
from modules.course.request import Request
from modules.course.schemas import Screen
from modules.course.services import SettingService, ThanksService
from modules.course.telegram import Sessions, notify


router = Router(name="group")
router.message.filter(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))


@router.message(F.migrate_to_chat_id)
async def follow_migration(message: Message, bot: Bot, sessions: Sessions, publisher: BoardPublisher) -> None:
    """Группа стала супергруппой: ID сменился, прежний пост редактировать нельзя.

    Если новый пост сейчас не отправился, его отправит фоновая задача.
    """
    async with publisher.lock, sessions.begin() as session:
        settings = SettingService(session=session)
        if message.chat.id != await settings.number(SettingKey.GROUP):
            return
        owner_id = await settings.number(SettingKey.OWNER)
        await settings.put(key=SettingKey.GROUP, value=message.migrate_to_chat_id)
        await settings.put(key=SettingKey.POST, value="")
        await settings.put(key=SettingKey.THREAD, value="")
        await settings.mark_board_dirty()
    sent = await publisher.try_sync()
    text = "Telegram преобразовал группу в супергруппу. " + (
        "Я отправил туда новую карту. Закрепи её вручную."
        if sent
        else "Новую карту пока отправить не удалось, я повторю попытку. Когда она появится, закрепи её вручную."
    )
    await notify(bot=bot, chat_id=owner_id, screen=Screen(text))


@router.message(Command("thanks", ignore_case=True), ~F.sender_chat)
async def give_thanks(message: Message, request: Request) -> None:
    actor, reply = request.person, message.reply_to_message
    if not actor or actor.step < 0:
        return
    async with request.sessions.begin() as session:
        if message.chat.id != await SettingService(session=session).number(SettingKey.GROUP):
            return
        # В теме форума Telegram сам ставит ответом сообщение о её создании
        answered = reply and not reply.sender_chat and not reply.forum_topic_created
        helper = reply.from_user if reply and answered else None
        accepted = (
            helper is not None
            and not helper.is_bot
            and await ThanksService(session=session).give(actor=actor, helper_telegram_id=helper.id, now=request.now)
        )
    username = (await request.bot.me()).username
    text = (
        "🤝 Спасибо учтено в номинации «Вклад в сообщество»."
        if accepted
        else f"Ответь командой /thanks@{username} на сообщение другого ученика. Каждого можно поблагодарить один раз в месяц."
    )
    await request.notify(chat_id=request.uid, screen=Screen(text))


@router.message(Command("connect", ignore_case=True))
async def offer_link(message: Message, request: Request) -> None:
    """Подтверждение приходит преподавателю в личный чат."""
    if not request.owner_id or not request.is_teacher:
        return
    chat = message.chat
    async with request.sessions.begin() as session:
        group = await SettingService(session=session).number(SettingKey.GROUP)
    if group not in (0, chat.id):
        await request.reply(Screen("Уже подключена другая группа. Сначала отключи её в настройках."))
        return
    thread = message.message_thread_id or 0 if message.is_topic_message else 0
    await request.open_form(Forms.link, ttl_seconds=LINK_TTL_SECONDS, chat=chat.id, thread=thread, mid=message.message_id)
    text = (
        f"Группа «{chat.title or chat.id}» ({chat.id}). Отправить карту с никами или именами "
        "учеников и текущими этапами? Если карта уже есть, будет создана новая копия."
    )
    await request.reply(Screen(text, [[btn(text="Опубликовать карту", data=f"link:{chat.id}:{message.message_id}")], HOME]))
