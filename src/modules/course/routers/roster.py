from typing import Final

from aiogram import Router
from aiogram.types import CallbackQuery

from common.keyboard import AWARDS_BUTTON, HOME, Row, btn, paged
from modules.course.filters import Action, Args
from modules.course.middlewares import TargetMiddleware
from modules.course.models import Job, Person
from modules.course.program import course
from modules.course.request import Request
from modules.course.schemas import Screen
from modules.course.screens.home import teacher_home
from modules.course.services import (
    EarnedMedalService,
    InterviewService,
    JobService,
    MedalService,
    MilestoneService,
    PersonService,
    PreferencesService,
)


DEFENSE: Final = "pass"

router = Router(name="roster")
card_router = Router(name="card")
card_router.callback_query.middleware(TargetMiddleware())


def card_row(uid: int) -> Row:
    return [btn(text="Карточка ученика", data=f"person:{uid}")]


@router.callback_query(Action("list"))
async def open_students(_: CallbackQuery, request: Request, args: Args) -> None:
    async with request.sessions.begin() as session:
        people = await PersonService(session=session).enrolled()
    rows = [[btn(text=f"{p.alias} · {course.code(p.step) or course.label(p.step)}", data=f"person:{p.telegram_id}")] for p in people]
    await request.reply(Screen(f"Ученики · {len(rows)}", paged(rows=rows, page=args.number(0), prefix="list:")))


@router.callback_query(Action("pending"))
async def open_applications(_: CallbackQuery, request: Request, args: Args) -> None:
    async with request.sessions.begin() as session:
        people = await PersonService(session=session).pending()
    rows = [[btn(text=person.alias, data=f"person:{person.telegram_id}")] for person in people]
    await request.reply(Screen(f"Заявки · {len(rows)}", paged(rows=rows, page=args.number(0), prefix="pending:")))


@card_router.callback_query(Action("person"))
async def open_card(_: CallbackQuery, request: Request, target: Person) -> None:
    async with request.sessions.begin() as session:
        month = (await PreferencesService(session=session).local(person_id=target.id, now=request.now)).month
        interviews = await InterviewService(session=session).monthly(person_id=target.id, month=month)
        job = await JobService(session=session).of(target.id)
    screen = _application_card(target) if target.step < 0 else _student_card(person=target, interviews=interviews, job=job)
    await request.reply(screen)


def _application_card(person: Person) -> Screen:
    uid = person.telegram_id
    return Screen(
        f"{person.alias} · {course.label(person.step)}\nTelegram ID: {uid}\nСверь ID с учеником перед зачислением.",
        [
            [btn(text="Зачислить на текущий этап", data=f"pick:{uid}")],
            [btn(text="Отклонить заявку", data=f"delete:{uid}")],
            HOME,
        ],
    )


def _student_card(*, person: Person, interviews: int, job: Job | None) -> Screen:
    uid, step = person.telegram_id, person.step
    keyboard = []
    if step <= course.interviews:
        special = {course.interviews: "Отметить трудоустройство", course.interviews - 1: "Завершить спринт 4"}
        action = special.get(step) or f"Зачесть защиту {course.code(step)}"
        keyboard.append([btn(text=action, data=f"set:{uid}:{person.revision}:{step + 1}:{DEFENSE}")])
    keyboard += [
        [btn(text="Изменить этап", data=f"pick:{uid}")],
        [btn(text="Выдать медаль", data=f"shelf:{uid}:0")],
        [btn(text=f"Собеседования · {interviews}", data=f"interviews:{uid}")],
    ]
    text = f"{person.alias} · {course.label(step)}\n{course.rank_line(step)}"
    if step == course.employed:
        keyboard.append([btn(text="Изменить должность" if job else "Указать должность", data=f"job:{uid}")])
    if step == course.employed and job:
        keyboard.append([btn(text="Удалить должность", data=f"clearjob:{uid}")])
        text += f"\n💼 {job.title}" + (" · на карте" if job.visible else " · скрыто от группы")
    return Screen(f"{text}\nTelegram ID: {uid}", [*keyboard, [btn(text="Удалить ученика", data=f"delete:{uid}")], HOME])


@card_router.callback_query(Action("pick"))
async def pick_step(_: CallbackQuery, request: Request, target: Person) -> None:
    uid = target.telegram_id
    rows = [[btn(text=course.label(step), data=f"set:{uid}:{target.revision}:{step}")] for step in range(course.employed + 1)]
    text = f"{target.alias} · Выбери текущий этап. Все предыдущие будут считаться пройденными."
    await request.reply(Screen(text, [*rows, card_row(uid)]))


@card_router.callback_query(Action("set"))
async def ask_step(_: CallbackQuery, request: Request, target: Person, args: Args) -> None:
    revision, step, uid = args.number(1), args.number(2), target.telegram_id
    if step is None or not course.has_step(step) or revision != target.revision or target.step == step:
        await request.reply_stale()
        return
    async with request.sessions.begin() as session:
        job = await JobService(session=session).of(target.id)
    text = (
        f"{target.alias}\nСейчас: {course.label(target.step)}\nПосле изменения: {course.label(step)}\n"
        f"{course.rank_line(step)}\n\nЭтап будет виден в группе."
    )
    if target.step == course.employed and job:
        text += "\nПри смене этапа должность будет удалена."
    suffix = f":{DEFENSE}" if args.text(3) == DEFENSE else ""
    confirm = btn(text="Подтвердить", data=f"move:{uid}:{revision}:{step}{suffix}")
    await request.reply(Screen(text, [[confirm], card_row(uid)]))


@card_router.callback_query(Action("move"))
async def move(_: CallbackQuery, request: Request, target: Person, args: Args) -> None:
    uid, old, new = target.telegram_id, target.step, args.number(2)
    defense = args.text(3) == DEFENSE
    async with request.sessions.begin() as session:
        moved = await PersonService(session=session).move(person_id=target.id, revision=args.number(1), step=new)
        if moved and new is not None:
            milestones = MilestoneService(session=session)
            await milestones.record(person_id=target.id, old=old, new=new, defense=defense, now=request.now)
    if not moved or new is None:
        await request.reply_stale()
        return
    synced = await request.publisher.try_sync()
    sent = await request.notify(chat_id=uid, screen=_move_notice(old=old, new=new, defense=defense))
    report = f"{target.alias} · {course.label(new)}\n{course.rank_line(new)}"
    if not synced:
        report += "\nИзменение сохранено, но карта не обновилась. Проверь настройки группы."
    if not sent:
        report += "\nЛичное уведомление не доставлено."
    job = [[btn(text="Указать должность", data=f"job:{uid}")]] if new == course.employed else []
    await request.reply(Screen(report, [*job, card_row(uid), HOME]))


def _move_notice(*, old: int, new: int, defense: bool) -> Screen:
    passed = defense and 0 <= old < course.interviews and new == old + 1
    if old < 0:
        head = "Заявка принята!"
    elif new == course.employed:
        head = "Поздравляем с трудоустройством!"
    else:
        head = f"✓ Зачтено — {course.stages[old].award}" if passed else "Этап обновлён."
    promoted = passed and course.rank(new) != course.rank(old)
    text = [head, f"Новый ранг — {course.rank(new)}" if promoted else course.rank_line(new)]
    if new != course.employed:
        text.append(course.label(new))
    if old >= 0:
        return Screen("\n".join(text))
    text += ["", "Вопрос дня приходит в 10:00. По умолчанию используется Москва. Выбери свой пояс."]
    return Screen("\n".join(text), [[btn(text="🕙 Часовой пояс", data="zone")], HOME])


@card_router.callback_query(Action("delete"))
async def ask_delete(_: CallbackQuery, request: Request, target: Person) -> None:
    uid = target.telegram_id
    text = f"Удалить запись «{target.alias}», прогресс и все награды без возможности отмены?"
    confirm = btn(text="Подтвердить удаление", data=f"remove:{uid}:{target.revision}:{int(target.created_at.timestamp())}")
    await request.reply(Screen(text, [[confirm], card_row(uid)]))


@card_router.callback_query(Action("remove"))
async def remove(_: CallbackQuery, request: Request, target: Person, args: Args) -> None:
    async with request.sessions.begin() as session:
        if target.revision != args.number(1) or int(target.created_at.timestamp()) != args.number(2):
            screen = await teacher_home(session)
        else:
            await PersonService(session=session).remove(target.id)
            screen = None
    if screen:
        await request.reply(screen)
        return
    synced = await request.publisher.try_sync()
    await request.reply(Screen("Запись удалена." + ("" if synced else " Карта пока не обновилась. Бот повторит попытку.")))


@card_router.callback_query(Action("give"))
async def ask_medal(_: CallbackQuery, request: Request, target: Person, args: Args) -> None:
    async with request.sessions.begin() as session:
        medal = await MedalService(session=session).get_one_or_none(id=args.uuid(1))
    if not medal or target.step < 0:
        await request.reply_stale()
        return
    confirm = btn(text="Подтвердить выдачу", data=f"grant:{target.telegram_id}:{medal.id}")
    await request.reply(Screen(f"Выдать «{medal.title}»? Получатель: {target.alias}.", [[confirm], card_row(target.telegram_id)]))


@card_router.callback_query(Action("grant"))
async def grant_medal(_: CallbackQuery, request: Request, target: Person, args: Args) -> None:
    async with request.sessions.begin() as session:
        medal = await MedalService(session=session).get_one_or_none(id=args.uuid(1))
        valid = medal and target.step >= 0
        granted = medal and valid and await EarnedMedalService(session=session).award(person_id=target.id, medal_id=medal.id)
    if not medal or not valid:
        await request.reply_stale()
        return
    keyboard = [card_row(target.telegram_id), HOME]
    if not granted:
        await request.reply(Screen("Эта медаль уже выдана.", keyboard))
        return
    notice = f"🏅 Новая медаль «{medal.title}» за тему {medal.topic}!\nПосмотри коллекцию в профиле."
    sent = await request.notify(chat_id=target.telegram_id, screen=Screen(notice, [[AWARDS_BUTTON], HOME]))
    status = "Ученик получил личное сообщение." if sent else "Уведомление не доставлено."
    await request.reply(Screen(f"Медаль «{medal.title}» выдана. {status}", keyboard))
