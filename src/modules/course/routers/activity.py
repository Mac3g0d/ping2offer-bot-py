from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from common.clock import CITIES, calendar, russian_zone, zone_name
from common.enum import Mute, NominationKind, QuestionKind
from common.keyboard import HOME
from modules.course.filters import Action, Args
from modules.course.request import Request
from modules.course.schemas import Screen
from modules.course.screens.award import awards_screen, own_nomination_screen, own_nominations_screen
from modules.course.screens.quiz import ZONE_ROW, answer_screen, mistakes_screen, question_screen, stats_screen, xp_screen
from modules.course.screens.zone import zone_screen
from modules.course.services import PreferencesService, QuestionService


router = Router(name="activity")


@router.callback_query(Action("daily"))
async def open_daily(_: CallbackQuery, request: Request) -> None:
    await _show_question(request=request, kind=QuestionKind.DAY)


@router.callback_query(Action("blitz"))
async def open_blitz(_: CallbackQuery, request: Request) -> None:
    await _show_question(request=request, kind=QuestionKind.WEEK)


async def _show_question(*, request: Request, kind: QuestionKind) -> None:
    async with request.sessions.begin() as session:
        screen = await question_screen(session=session, person_id=request.student.id, kind=kind, now=request.now)
    if screen:
        await request.reply(screen)


@router.callback_query(Action("answer"))
async def answer_question(_: CallbackQuery, request: Request, args: Args) -> None:
    person_id, now = request.student.id, request.now
    async with request.sessions.begin() as session:
        service = QuestionService(session=session)
        answer = await service.check(person_id=person_id, token=args.text(0), choice=args.number(1), now=now)
        week = (await service.today(person_id=person_id, now=now)).week
        blitz = await service.repository.blitz(person_id=person_id, week=week)
    if answer:
        await request.reply(answer_screen(answer=answer, blitz=blitz))
    else:
        await request.reply(Screen("Этот вопрос уже закрыт или принадлежит другому участнику."))


@router.callback_query(Action("stats"))
async def open_stats(_: CallbackQuery, request: Request, args: Args) -> None:
    if args.text(0) == "xp":
        await request.reply(xp_screen())
        return
    async with request.sessions.begin() as session:
        screen = await stats_screen(session=session, person_id=request.student.id, now=request.now)
    await request.reply(screen)


@router.callback_query(Action("errors"))
async def open_mistakes(_: CallbackQuery, request: Request, args: Args) -> None:
    async with request.sessions.begin() as session:
        screen = await mistakes_screen(session=session, person_id=request.student.id, page=args.number(0))
    await request.reply(screen)


@router.callback_query(Action("awards"))
async def open_awards(_: CallbackQuery, request: Request, args: Args) -> None:
    section, person, now = args.text(0), request.student, request.now
    async with request.sessions.begin() as session:
        if section == "list":
            screen = await own_nominations_screen(session=session, person_id=person.id, now=now)
        elif section in NominationKind:
            kind = NominationKind(section)
            screen = await own_nomination_screen(session=session, person_id=person.id, kind=kind, page=args.number(1), now=now)
        else:
            screen = await awards_screen(session=session, person=person, now=now)
    await request.reply(screen)


@router.callback_query(Action("zone", "offset"))
async def open_zones(_: CallbackQuery, request: Request) -> None:
    await _change_zone(request=request, zone=None)


@router.callback_query(Action("city"))
async def choose_city(_: CallbackQuery, request: Request, args: Args) -> None:
    i = args.number(0)
    await _change_zone(request=request, zone=CITIES[i][1] if i is not None and 0 <= i < len(CITIES) else None)


@router.callback_query(Action("utc"))
async def choose_offset(_: CallbackQuery, request: Request, args: Args) -> None:
    await _change_zone(request=request, zone=russian_zone(f"{args.text(0)}:00"))


@router.message(Command("tz", ignore_case=True))
async def choose_zone(_: Message, request: Request, command: CommandObject) -> None:
    await _change_zone(request=request, zone=russian_zone((command.args or "").partition(" ")[0]))


async def _change_zone(*, request: Request, zone: str | None) -> None:
    person_id, now = request.student.id, request.now
    async with request.sessions.begin() as session:
        if zone:
            service = PreferencesService(session=session)
            later = await service.set_zone(person_id=person_id, zone=zone, now=now)
            muted = (await service.current(person_id)).muted
            applied = "Изменение вступит в силу после полуночи по прежнему времени." if later else "Настройка сохранена."
            text = (
                f"Выбран пояс {zone_name(zone)} · сейчас {calendar(ms=now, zone=zone).time}. {applied}"
                f" Рассылка — в 10:00 по выбранному времени.{' Сейчас рассылка отключена.' if muted else ''}"
            )
            screen = Screen(text, [ZONE_ROW, HOME])
        else:
            screen = await zone_screen(session=session, person_id=person_id, now=now)
    await request.reply(screen)


@router.callback_query(Action("on"))
async def unmute(_: CallbackQuery, request: Request) -> None:
    async with request.sessions.begin() as session:
        await PreferencesService(session=session).set_muted(person_id=request.student.id, muted=Mute.OFF)
    await request.reply(Screen("Рассылка включена.", [ZONE_ROW, HOME]))


@router.callback_query(Action("off"))
async def mute(_: CallbackQuery, request: Request) -> None:
    async with request.sessions.begin() as session:
        await PreferencesService(session=session).set_muted(person_id=request.student.id, muted=Mute.BY_STUDENT)
    await request.reply(Screen("Рассылка выключена. Вопросы доступны в профиле.", [ZONE_ROW, HOME]))
