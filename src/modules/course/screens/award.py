from typing import Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from common.clock import month_title, previous_month
from common.enum import NominationKind
from common.keyboard import AWARDS_BUTTON, HOME, Keyboard, arrows, btn
from common.text import chunks, clamp_page, russian_key
from modules.course.consts import INTERVIEW_XP
from modules.course.models import Person
from modules.course.nominations import NOMINATIONS
from modules.course.schemas import MonthResults, Screen
from modules.course.services import EarnedMedalService, InterviewService, NominationService, QuestionService


LEADERS_PAGE: Final = 15
HISTORY_PAGE: Final = 12
WINNERS_SHOWN: Final = 6
PRIZE_MARKS: Final = "🥇🥈🥉"
RULES_ROW: Final = [btn(text="Условия номинаций", data="honors:rules")]
SETTLED_AT: Final = "1-го числа в 01:00 МСК"


async def leaders_screen(*, session: AsyncSession, person_id: UUID | None, mode: str, page: int | None, now: int) -> Screen:
    month = (await QuestionService(session=session).today(person_id=person_id, now=now)).month
    if mode == "prev":
        month = previous_month(month)
    period = None if mode == "all" else month
    scores = await NominationService(session=session).scores(month=period, now=now)
    places = {xp: i for i, xp in enumerate(dict.fromkeys(score.xp for score in scores), 1)}
    text = ["🏆 " + (month_title(period) if period else "За всё время")]
    me = next((score for score in scores if score.person_id == person_id), None)
    if me:
        text.append(f"Твоё место · {places[me.xp]}   |   {me.xp} XP")
    text.append("")
    pages = chunks(items=scores, size=LEADERS_PAGE)
    current = clamp_page(page=page, pages=len(pages))
    for score in pages[current] if pages else []:
        place = places[score.xp]
        mark = PRIZE_MARKS[place - 1] if place <= len(PRIZE_MARKS) else f"{place}."
        text.append(f"{mark} {score.alias} · {score.xp} XP" + ("  ← ты" if score.person_id == person_id else ""))
    if not scores:
        text.append("Пока нет набранных XP.")
    return Screen(
        "\n".join(text),
        [
            *arrows(page=current, pages=len(pages), prefix=f"leaders:{mode}:"),
            [btn(text="За месяц", data="leaders:month"), btn(text="За всё время", data="leaders:all")],
            [btn(text="Прошлый месяц", data="leaders:prev")],
            [btn(text="Номинации", data="honors:" + ("prev" if mode == "prev" else "month"))],
            HOME,
        ],
    )


async def honors_screen(*, session: AsyncSession, person_id: UUID | None, prev: bool, username: str, now: int) -> Screen:
    service = NominationService(session=session)
    month = (await QuestionService(session=session).today(person_id=person_id, now=now)).month
    if prev:
        month = previous_month(month)
    other = btn(text="Текущий месяц", data="honors:month") if prev else btn(text="Прошлый месяц", data="honors:prev")
    keyboard = [[other], RULES_ROW, [btn(text="Рейтинги", data="leaders")], HOME]
    first = await service.first_month()
    if month < first:
        return Screen(f"Первый месяц в истории наград — {month_title(first)}.", keyboard)
    results = await service.results(month=month, now=now)
    status = "Итоги месяца · бонусы начислены" if results.closed else f"Предварительные результаты · итоги {SETTLED_AT}"
    text = [
        "🏅 Номинации · " + month_title(month),
        status,
        "",
        "Достижения",
        *_winners(results=results, person_id=person_id),
        "",
        "При равенстве результатов награду получают все лидеры. Бонусы идут только в общий рейтинг.",
        "",
        (
            "Чтобы поблагодарить ученика, ответь на его сообщение в группе командой "
            f"/thanks@{username}. Каждого можно поблагодарить раз в месяц."
        ),
    ]
    return Screen("\n".join(text), keyboard)


def _winners(*, results: MonthResults, person_id: UUID | None) -> list[str]:
    text = []
    for kind, nomination in NOMINATIONS.items():
        if kind == NominationKind.LEADER:
            text += ["", "Лидеры месяца"]
        people = sorted((w for w in results.winners if w.kind == kind), key=lambda winner: russian_key(winner.alias))
        shown = people[:WINNERS_SHOWN]
        me = next((winner for winner in people if winner.person_id == person_id), None)
        if me and me not in shown:
            shown[-1] = me
        names = ", ".join(winner.alias for winner in shown)
        if len(people) > WINNERS_SHOWN:
            names += f" и ещё {len(people) - WINNERS_SHOWN}"
        text += [f"{nomination.title} · +{people[0].xp if people else nomination.xp} XP", names or "—"]
    return text


def rules_screen(*, for_teacher: bool) -> Screen:
    text = ["🏅 Условия номинаций", "", "Достижения получают все, кто выполнил условие."]
    for kind, nomination in NOMINATIONS.items():
        if kind == NominationKind.LEADER:
            text += ["", "В соревнованиях побеждают все, кто делит лучший результат выше нуля."]
        text += ["", f"{nomination.title} · +{nomination.xp} XP", nomination.rule]
    text += ["", f"Итоги подводим {SETTLED_AT}. Бонусы идут только в общий рейтинг."]
    awards: Keyboard = [] if for_teacher else [[AWARDS_BUTTON]]
    return Screen("\n".join(text), [[btn(text="Номинации месяца", data="honors:month")], *awards, HOME])


async def awards_screen(*, session: AsyncSession, person: Person, now: int) -> Screen:
    interviews = InterviewService(session=session)
    history = await NominationService(session=session).history(person_id=person.id, now=now)
    month = (await QuestionService(session=session).today(person_id=person.id, now=now)).month
    medals = await EarnedMedalService(session=session).count(person_id=person.id)
    confirmed = await interviews.total(person.id)
    text = [
        "Мои награды",
        "",
        f"🎖 Медалей · {medals}",
        f"🏅 Номинаций · {len(history)}   |   +{sum(row.xp for row in history)} XP",
        f"💼 Собеседований · {confirmed}   |   +{confirmed * INTERVIEW_XP} XP",
        f"За текущий месяц подтверждено · {await interviews.monthly(person_id=person.id, month=month)}",
        "",
        "Бонусы входят только в общий рейтинг.",
    ]
    links = [btn(text="🎖 Медали", data=f"shelf:{person.telegram_id}:0"), btn(text="🏅 Номинации", data="awards:list")]
    return Screen("\n".join(text), [links, RULES_ROW, HOME])


async def own_nominations_screen(*, session: AsyncSession, person_id: UUID, now: int) -> Screen:
    history = await NominationService(session=session).history(person_id=person_id, now=now)
    hint = "Нажми на награду, чтобы посмотреть месяцы." if history else "Здесь появятся награды после подведения итогов месяца."
    keyboard = []
    for kind, nomination in NOMINATIONS.items():
        n = sum(row.kind == kind for row in history)
        if n:
            keyboard.append([btn(text=f"{nomination.title} ×{n}", data=f"awards:{kind}:0")])
    return Screen(
        f"🏅 Мои номинации · {len(history)}   |   +{sum(row.xp for row in history)} XP\n\n{hint}",
        [*keyboard, [btn(text="Номинации месяца", data="honors:month")], RULES_ROW, [AWARDS_BUTTON], HOME],
    )


async def own_nomination_screen(*, session: AsyncSession, person_id: UUID, kind: NominationKind, page: int | None, now: int) -> Screen:
    history = await NominationService(session=session).history(person_id=person_id, now=now)
    rows = [row for row in history if row.kind == kind]
    pages = chunks(items=rows, size=HISTORY_PAGE)
    current = clamp_page(page=page, pages=len(pages))
    months = [f"{month_title(row.month)} · +{row.xp} XP" for row in (pages[current] if pages else [])]
    nav = arrows(page=current, pages=len(pages), prefix=f"awards:{kind}:", back="Новее", more="Раньше")
    return Screen(
        "\n".join([f"{NOMINATIONS[kind].title} ×{len(rows)}", NOMINATIONS[kind].rule, "", *months]),
        [*nav, [btn(text="🏅 Номинации", data="awards:list")], [AWARDS_BUTTON], HOME],
    )
