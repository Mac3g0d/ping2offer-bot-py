import pytest

from aiogram.test import UserActor
from sqlalchemy import select

from common.enum import NominationKind, SettingKey
from modules.course.consts import DAILY_XP, INTERVIEW_XP, STREAK_GOAL_DAYS
from modules.course.models import Milestone, Nomination, Person
from modules.course.nominations import NOMINATIONS
from modules.course.services import InterviewService, MilestoneService, NominationService, SettingService
from modules.course.telegram import Sessions
from tests.consts import (
    DEFENSE_EVENTS,
    FEBRUARY,
    ILYA,
    JANUARY,
    JANUARY_CLOSED,
    JANUARY_LAST_MOMENT,
    LEADER_KINDS,
    STREAK_KINDS,
    TEACHER,
    WEEK,
    ms,
)
from tests.factories import QuestionFactory, ThanksFactory
from tests.fixtures.database import FakeClock
from tests.fixtures.quiz import Student
from tests.fixtures.telegram import Press


async def test_month_stays_open_until_kaliningrad_midnight(quiz: Student, clock: FakeClock, ilya: Person, sessions: Sessions) -> None:
    await quiz.answer_daily(person=ilya)
    clock.time = JANUARY_LAST_MOMENT

    async with sessions.begin() as session:
        history = await NominationService(session=session).history(person_id=ilya.id, now=clock())

    assert history == [], "месяц закрыт раньше времени"


async def test_equal_results_share_awards(quiz: Student, ilya: Person, timur: Person, thanks_factory: ThanksFactory) -> None:
    await thanks_factory.create_async(actor_id=ilya.id, helper_id=timur.id)
    await thanks_factory.create_async(actor_id=timur.id, helper_id=ilya.id)
    for person in (ilya, timur):
        await quiz.answer_daily(person=person)
        async with quiz.sessions.begin() as session:
            await MilestoneService(session=session).record(person_id=person.id, old=0, new=1, defense=True, now=quiz.clock())
            await InterviewService(session=session).confirm(person_id=person.id, month=JANUARY, n=2, now=quiz.clock())
    quiz.clock.time = JANUARY_CLOSED
    expected = {
        NominationKind.FIRST,
        NominationKind.HELP,
        NominationKind.INTERVIEWS,
        NominationKind.LEADER,
        NominationKind.PROGRESS,
    }
    bonuses = sum(NOMINATIONS[kind].xp for kind in expected)

    async with quiz.sessions.begin() as session:
        await NominationService(session=session).settle(quiz.clock())

    async with quiz.sessions.begin() as session:
        service = NominationService(session=session)
        for person in (ilya, timur):
            history = await service.history(person_id=person.id, now=quiz.clock())
            points = await service.points(person_id=person.id, month=FEBRUARY, now=quiz.clock())
            assert {row.kind for row in history} == expected, f"неверные номинации: {person.alias}"
            assert points.total == DAILY_XP + 2 * INTERVIEW_XP + bonuses, f"неверный общий XP: {person.alias}"
            assert points.monthly == 0, "бонусы попали в месячный рейтинг"


async def test_missed_months_are_settled_after_downtime(clock: FakeClock, ilya: Person, sessions: Sessions) -> None:
    async with sessions.begin() as session:
        await InterviewService(session=session).confirm(person_id=ilya.id, month=JANUARY, n=1, now=clock())
    clock.time = ms("2027-04-10T12:00:00Z")

    async with sessions.begin() as session:
        opened = await NominationService(session=session).settle(clock())

    async with sessions.begin() as session:
        history = await NominationService(session=session).history(person_id=ilya.id, now=clock())
        assert opened == "2027-04", "подведены не все месяцы"
        assert [row.kind for row in history] == [NominationKind.INTERVIEWS], "неверные номинации"


async def test_closed_month_does_not_accept_interviews(clock: FakeClock, ilya: Person, sessions: Sessions) -> None:
    clock.time = JANUARY_CLOSED

    async with sessions.begin() as session:
        saved = await InterviewService(session=session).confirm(person_id=ilya.id, month=JANUARY, n=5, now=clock())

    assert not saved, "закрытый месяц изменён"


async def test_accuracy_and_streak(
    question_factory: QuestionFactory,
    ilya: Person,
    timur: Person,
    sessions: Sessions,
) -> None:
    for day in range(1, STREAK_GOAL_DAYS + 1):
        date = f"{JANUARY}-{day:02}"
        await question_factory.create_async(person_id=ilya.id, period=date, answered=date, streak=day)
        await question_factory.create_async(
            person_id=timur.id,
            period=date,
            answered=date,
            streak=day,
            correct=day > STREAK_GOAL_DAYS // 2,
            xp=0,
        )

    async with sessions.begin() as session:
        service = NominationService(session=session)
        precise = {row.kind for row in await service.history(person_id=ilya.id, now=JANUARY_CLOSED)}
        steady = {row.kind for row in await service.history(person_id=timur.id, now=JANUARY_CLOSED)}

    assert precise == LEADER_KINDS, "неверные награды лидера"
    assert steady == STREAK_KINDS, "неверные награды за серию"


async def test_four_perfect_blitzes(quiz: Student, clock: FakeClock, ilya: Person, timur: Person, sessions: Sessions) -> None:
    for week in range(4):
        await quiz.finish_blitz(person=ilya)
        await quiz.finish_blitz(person=timur, correct=5 if week else 0)
        clock.time += WEEK

    async with sessions.begin() as session:
        results = await NominationService(session=session).results(month=JANUARY, now=clock())

    experts = [winner.person_id for winner in results.winners if winner.kind == NominationKind.BLITZ]
    assert experts == [ilya.id], "неверные эксперты блица"


async def test_corrections_are_not_defenses(press: Press, ilya: Person, timur: Person, sessions: Sessions) -> None:
    for data in ("move:1:0:1:pass", "move:1:1:0", "move:1:2:1:pass", f"move:{timur.telegram_id}:0:7"):
        await press(TEACHER, data)

    async with sessions.begin() as session:
        milestones = list(await session.scalars(select(Milestone)))
    assert {row.event for row in milestones} == DEFENSE_EVENTS, "ручная правка засчитана как защита"
    assert {row.person_id for row in milestones} == {ilya.id}, "защита записана другому ученику"


@pytest.mark.usefixtures("nomination")
@pytest.mark.parametrize(("data", "fragment"), [("honors:month", "февраль 2027"), ("honors:prev", "Итоги месяца")])
async def test_honors_after_month_is_closed(student: UserActor, press: Press, clock: FakeClock, data: str, fragment: str) -> None:
    clock.time = JANUARY_CLOSED

    await press(ILYA, data)

    assert fragment in student.chat.messages[-1].text, "неверный экран номинаций"


async def test_own_nomination_shows_month(
    student: UserActor,
    press: Press,
    clock: FakeClock,
    nomination: Nomination,
    sessions: Sessions,
) -> None:
    async with sessions.begin() as session:
        await SettingService(session=session).put(key=SettingKey.AWARDS_CURSOR, value=FEBRUARY)
    clock.time = JANUARY_CLOSED

    await press(ILYA, f"awards:{nomination.kind}:0")

    assert f"январь 2027 г. · +{nomination.xp} XP" in student.chat.messages[-1].text, "нет месяца награды"
