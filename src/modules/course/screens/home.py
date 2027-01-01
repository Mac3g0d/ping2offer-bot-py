from sqlalchemy.ext.asyncio import AsyncSession

from common.enum import SettingKey
from common.keyboard import AWARDS_BUTTON, HOME, Row, btn
from modules.course.consts import PENDING
from modules.course.forms import Forms
from modules.course.models import Job, Person
from modules.course.program import course
from modules.course.request import Request
from modules.course.schemas import Screen
from modules.course.services import (
    EarnedMedalService,
    JobService,
    NominationService,
    PersonService,
    QuestionService,
    SettingService,
)


def visibility_row(job: Job) -> Row:
    text = "Скрыть должность" if job.visible else "Показать должность на карте"
    return [btn(text=text, data=f"visibility:{job.token}")]


async def teacher_home(session: AsyncSession) -> Screen:
    n = await PersonService(session=session).count(Person.step == PENDING)
    group = "Группа подключена" if await SettingService(session=session).text(SettingKey.GROUP) else "Группа пока не подключена"
    return Screen(
        f"⚙️ Преподаватель\n{group}\nЗаявок на вход: {n}",
        [
            [btn(text=f"Заявки · {n}", data="pending:0"), btn(text="Ученики", data="list:0")],
            [btn(text="Карта группы", data="map"), btn(text="Настройка группы", data="settings")],
            [btn(text="🎖 Медали", data="shelf:0:0"), btn(text="Новая медаль", data="new")],
            [btn(text="Банк вопросов", data="preview"), btn(text="🏆 Рейтинги", data="leaders")],
        ],
    )


async def identity_screen(*, session: AsyncSession, request: Request) -> Screen:
    """Показывает, что увидит группа, до сохранения."""
    person = request.person
    alias = await PersonService(session=session).propose_alias(request.user)
    nonce = await request.open_form(Forms.identity, alias=alias, previous=person.alias if person else None)
    intro = "Обновить подпись на карте?" if person else "Привет! 👋 Это Ping2Offer."
    visibility = f"👤 Подпись на карте — {alias}\nГруппа увидит эту подпись и твой текущий этап, включая трудоустройство."
    note = (
        "Твой прогресс и медали сохранятся."
        if person
        else "Бот сохранит твой Telegram ID, подпись и прогресс. После одобрения группа увидит этап и "
        "набранные XP. Вопрос дня приходит в личку в 10:00. В профиле можно выбрать часовой пояс "
        "или отключить рассылку."
    )
    keyboard = [[btn(text="Обновить подпись" if person else "Подать заявку", data=f"identity:{nonce}")]]
    return Screen(f"{intro}\n\n{visibility}\n\n{note}", [*keyboard, HOME] if person else keyboard)


async def student_home(*, session: AsyncSession, request: Request) -> Screen:
    person = request.person
    if not person:
        return await identity_screen(session=session, request=request)
    renamed = person.alias != await PersonService(session=session).propose_alias(request.user)
    rename = [[btn(text="Использовать имя из Telegram", data="rename")]] if renamed else []
    if person.step < 0:
        return Screen(
            f"Заявка на имя «{person.alias}» ждёт подтверждения преподавателя.",
            [[btn(text="Проверить статус", data="home")], *rename, [btn(text="Отозвать заявку", data="withdraw")]],
        )
    job = await JobService(session=session).of(person.id) if person.step == course.employed else None
    keyboard = [
        [btn(text="Вопрос дня", data="daily"), btn(text="⚡ Блиц недели", data="blitz")],
        [btn(text="📊 Моя активность", data="stats"), btn(text="🏆 Рейтинги", data="leaders")],
        [btn(text="Мой путь", data="path"), AWARDS_BUTTON],
        [btn(text="Карта группы", data="map"), btn(text="Кто со мной?", data=f"peers:{person.step}:0")],
        *([visibility_row(job)] if job else []),
        *rename,
    ]
    return Screen("\n".join(await _profile(session=session, person=person, job=job, now=request.now)), keyboard)


async def home_screen(*, session: AsyncSession, request: Request) -> Screen:
    return await teacher_home(session) if request.is_teacher else await student_home(session=session, request=request)


async def _profile(*, session: AsyncSession, person: Person, job: Job | None, now: int) -> list[str]:
    step, total = person.step, len(course.stages)
    questions, nominations = QuestionService(session=session), NominationService(session=session)
    today = await questions.today(person_id=person.id, now=now)
    points = await nominations.points(person_id=person.id, month=today.month, now=now)
    medals = await EarnedMedalService(session=session).count(person_id=person.id)
    text = [course.rank_line(step)]
    if step < course.interviews:
        text.append("Текущий спринт — " + course.label(step))
    elif step == course.interviews:
        text.append(course.label(step))
    if job:
        text += ["💼 " + job.title, "Должность видна группе" if job.visible else "Должность скрыта от группы"]
    done = min(step, total)
    return [
        *text,
        "",
        "".join("🟩" if i < done else "🟧" if i == step else "⬜" for i in range(total)),
        f"Пройдено этапов: {done} из {total}",
        "",
        f"🔥 Серия · {await questions.streak(person_id=person.id, today=today)} дн.",
        f"XP за месяц · {points.monthly}   |   Всего · {points.total}",
        f"🎖 Медалей: {medals}   |   🏅 Номинаций: {await nominations.count(person_id=person.id)}",
    ]
