from aiogram import Router
from aiogram.fsm.state import State
from aiogram.types import CallbackQuery

from common.keyboard import AWARDS_BUTTON, HOME, btn
from modules.course.consts import INTERVIEW_XP
from modules.course.filters import Action, Args
from modules.course.forms import Form, Forms
from modules.course.middlewares import TargetMiddleware
from modules.course.models import Person
from modules.course.request import Request
from modules.course.routers.roster import card_row
from modules.course.schemas import Screen
from modules.course.screens.home import teacher_home
from modules.course.services import InterviewService, PreferencesService


router = Router(name="interview")
router.callback_query.middleware(TargetMiddleware())


def xp_change(delta: int) -> str:
    return f"{'+' if delta > 0 else '−'}{INTERVIEW_XP} XP"


async def _month(*, request: Request, target: Person) -> tuple[str, int]:
    async with request.sessions.begin() as session:
        month = (await PreferencesService(session=session).local(person_id=target.id, now=request.now)).month
        return month, await InterviewService(session=session).monthly(person_id=target.id, month=month)


async def _valid_form(*, request: Request, target: Person, state: State, nonce: str) -> Form | None:
    """Форма актуальна: тот же ученик, месяц не сменился, число никто не изменил."""
    form = request.form
    month, n = await _month(request=request, target=target)
    valid = form and target.step >= 0 and form.confirms(state=state, nonce=nonce, target=target.telegram_id, month=month, n=n)
    return form if valid else None


@router.callback_query(Action("interviews"))
async def open_interviews(_: CallbackQuery, request: Request, target: Person) -> None:
    if target.step < 0:
        async with request.sessions.begin() as session:
            screen = await teacher_home(session)
        await request.reply(screen)
        return
    uid = target.telegram_id
    month, n = await _month(request=request, target=target)
    nonce = await request.open_form(Forms.interviews, target=uid, n=n, month=month)
    choices = [btn(text="Добавить 1", data=f"iv:{uid}:{nonce}:1")]
    if n:
        choices.append(btn(text="Убрать 1", data=f"iv:{uid}:{nonce}:-1"))
    text = (
        f"{target.alias} · Собеседования · {month}\nПодтверждено за месяц · {n}\n"
        f"В общем рейтинге · +{n * INTERVIEW_XP} XP\n\n"
        "Учитывай каждую состоявшуюся встречу с работодателем один раз. "
        "В конце месяца все лидеры получат ещё по 100 XP."
    )
    await request.reply(Screen(text, [choices, card_row(uid), HOME]))


@router.callback_query(Action("iv"))
async def ask_interview(_: CallbackQuery, request: Request, target: Person, args: Args) -> None:
    form, delta = await _valid_form(request=request, target=target, state=Forms.interviews, nonce=args.text(1)), args.number(2)
    if not form or delta not in (1, -1) or form["n"] + delta < 0:
        await request.reply_stale()
        return
    uid, n, month = target.telegram_id, form["n"], form["month"]
    nonce = await request.open_form(Forms.interview_confirm, target=uid, n=n, month=month, next=n + delta)
    text = (
        f"{target.alias} · {month}\nСобеседования за месяц · {n} → {n + delta}\n"
        f"Общий рейтинг · {xp_change(delta)}\nУченик получит уведомление."
    )
    confirm = [btn(text="Подтвердить", data=f"ivok:{uid}:{nonce}")]
    await request.reply(Screen(text, [confirm, [btn(text="Собеседования", data=f"interviews:{uid}")], card_row(uid)]))


@router.callback_query(Action("ivok"))
async def save_interview(_: CallbackQuery, request: Request, target: Person, args: Args) -> None:
    uid = target.telegram_id
    form = await _valid_form(request=request, target=target, state=Forms.interview_confirm, nonce=args.text(1))
    saved = False
    if form:
        async with request.sessions.begin() as session:
            service = InterviewService(session=session)
            saved = await service.confirm(person_id=target.id, month=form["month"], n=form["next"], now=request.now)
    if not form or not saved:
        await request.reply_stale()
        return
    text = (
        f"💼 Собеседования · {form['month']}\nПодтверждено за месяц · {form['next']}\nОбщий рейтинг · {xp_change(form['next'] - form['n'])}"
    )
    sent = await request.notify(chat_id=uid, screen=Screen(text, [[AWARDS_BUTTON], HOME]))
    report = f"{target.alias}\n{text}" + ("" if sent else "\nУведомление не доставлено.")
    await request.reply(Screen(report, [[btn(text="Собеседования", data=f"interviews:{uid}")], card_row(uid), HOME]))
