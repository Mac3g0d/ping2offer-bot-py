from common.enum import QuestionKind
from modules.course.consts import BLITZ_SIZE, BLITZ_XP, DAILY_XP
from modules.course.models import Person
from modules.course.schemas import Streak
from modules.course.services import NominationService, PersonService, PreferencesService, QuestionService
from modules.course.telegram import Sessions
from tests.consts import DAY, JANUARY, MONDAY, WEEK, ms
from tests.fixtures.database import FakeClock
from tests.fixtures.quiz import Student


async def test_application_gets_no_questions(quiz: Student, newcomer: Person) -> None:
    assert await quiz.questions(person=newcomer) == [], "вопрос выдан до зачисления"


async def test_daily_question_is_fixed_for_the_day(quiz: Student, ilya: Person, sessions: Sessions) -> None:
    [first] = await quiz.questions(person=ilya)
    async with sessions.begin() as session:
        await PersonService(session=session).move(person_id=ilya.id, revision=0, step=5)

    [second] = await quiz.questions(person=ilya)

    assert second.token == first.token, "вопрос сменился в течение дня"


async def test_daily_questions_do_not_repeat_for_a_month(quiz: Student, clock: FakeClock, ilya: Person) -> None:
    questions = []
    for i in range(30):
        clock.time = MONDAY + i * DAY
        questions.append(await quiz.answer_daily(person=ilya))

    assert len({question.number for question in questions}) == len(questions), "вопросы повторились"
    for day, question in enumerate(questions, 1):
        assert question.xp == DAILY_XP + Streak(day).bonus, f"неверный XP в день {day}"


async def test_daily_section_follows_stage(quiz: Student, timur: Person) -> None:
    [question] = await quiz.questions(person=timur)

    assert question.section == "3.3", "вопрос из чужого раздела"


async def test_repeated_answer_changes_nothing(quiz: Student, ilya: Person) -> None:
    question = await quiz.answer_daily(person=ilya)

    repeated = await quiz.answer(person=ilya, question=question, right=False)

    assert repeated is not None, "повторный ответ не распознан"
    assert repeated.repeated, "ответ принят второй раз"
    assert repeated.question.xp == DAILY_XP, "повтор изменил XP"


async def test_foreign_question_is_rejected(quiz: Student, ilya: Person, timur: Person) -> None:
    [question] = await quiz.questions(person=ilya)

    assert await quiz.answer(person=timur, question=question) is None, "принят ответ на чужой вопрос"


async def test_yesterday_question_is_closed(quiz: Student, clock: FakeClock, ilya: Person) -> None:
    [question] = await quiz.questions(person=ilya)
    clock.time += DAY

    assert await quiz.answer(person=ilya, question=question) is None, "принят ответ на вчерашний вопрос"


async def test_wrong_answer_keeps_streak(quiz: Student, clock: FakeClock, ilya: Person) -> None:
    await quiz.answer_daily(person=ilya)
    clock.time += DAY
    wrong = await quiz.answer_daily(person=ilya, right=False)
    clock.time += DAY

    third = await quiz.answer_daily(person=ilya)

    assert wrong.xp == 0, "XP начислен за ошибку"
    assert third.streak == (wrong.streak or 0) + 1, "ошибка прервала серию"
    assert third.xp == DAILY_XP + Streak(3).bonus, "бонус за серию потерян"


async def test_missed_day_breaks_streak(quiz: Student, clock: FakeClock, ilya: Person) -> None:
    await quiz.answer_daily(person=ilya)
    clock.time += 2 * DAY

    question = await quiz.answer_daily(person=ilya)

    assert question.streak == 1, "серия пережила пропуск"


async def test_blitz_is_shared_by_the_group(quiz: Student, ilya: Person, timur: Person) -> None:
    mine = await quiz.questions(person=ilya, kind=QuestionKind.WEEK)

    other = await quiz.questions(person=timur, kind=QuestionKind.WEEK)

    assert len(mine) == BLITZ_SIZE, "неверный размер блица"
    assert [q.number for q in mine] == [q.number for q in other], "у учеников разные вопросы"


async def test_blitz_questions_go_in_order(quiz: Student, ilya: Person) -> None:
    questions = await quiz.questions(person=ilya, kind=QuestionKind.WEEK)

    assert await quiz.answer(person=ilya, question=questions[3]) is None, "принят ответ не по порядку"


async def test_blitz_gives_xp_without_streak(quiz: Student, clock: FakeClock, ilya: Person, sessions: Sessions) -> None:
    await quiz.finish_blitz(person=ilya)

    async with sessions.begin() as session:
        service = QuestionService(session=session)
        today = await service.today(person_id=ilya.id, now=clock())
        points = await NominationService(session=session).points(person_id=ilya.id, month=JANUARY, now=clock())
        assert points.total == BLITZ_SIZE * BLITZ_XP, "неверный XP за блиц"
        assert await service.streak(person_id=ilya.id, today=today) == 0, "блиц повлиял на серию"


async def test_next_blitz_has_new_questions(quiz: Student, clock: FakeClock, ilya: Person) -> None:
    first = await quiz.questions(person=ilya, kind=QuestionKind.WEEK)
    clock.time += WEEK

    second = await quiz.questions(person=ilya, kind=QuestionKind.WEEK)

    assert not {q.number for q in first} & {q.number for q in second}, "вопросы прошлой недели повторились"


async def test_zone_change_gives_no_second_question(quiz: Student, clock: FakeClock, ilya: Person, sessions: Sessions) -> None:
    answered = await quiz.answer_daily(person=ilya)
    async with sessions.begin() as session:
        await PreferencesService(session=session).set_zone(person_id=ilya.id, zone="Asia/Kamchatka", now=clock())
    clock.time = ms("2027-01-04T13:00:00Z")

    [question] = await quiz.questions(person=ilya)

    assert question.token == answered.token, "после смены пояса выдан второй вопрос за день"


async def test_delayed_zone_change_keeps_streak(quiz: Student, clock: FakeClock, ilya: Person, sessions: Sessions) -> None:
    answered = await quiz.answer_daily(person=ilya)
    async with sessions.begin() as session:
        await PreferencesService(session=session).set_zone(person_id=ilya.id, zone="Asia/Kamchatka", now=clock())
    clock.time = ms("2027-01-04T21:00:00Z")

    question = await quiz.answer_daily(person=ilya)

    assert question.period == "2027-01-05", "новый пояс не включился"
    assert question.streak == (answered.streak or 0) + 1, "смена пояса прервала серию"


async def test_removed_student_gets_no_preferences(ilya: Person, sessions: Sessions) -> None:
    async with sessions.begin() as session:
        await PersonService(session=session).remove(ilya.id)

    async with sessions.begin() as session:
        service = PreferencesService(session=session)
        await service.change(person_id=ilya.id, last_send="2027-01-04")
        assert await service.saved(ilya.id) is None, "настройки созданы для удалённого ученика"
