from ping2offer.quiz import BANK, Quiz, bonus
from tests.constants import DAY, MONDAY, ms
from tests.factories import PreferencesFactory


def test_question_bank():
    questions = [q for rows in BANK.values() for q in rows]
    assert len(questions) >= 270
    assert len({q[0] for q in questions}) == len(questions)


def test_bonus_cycle():
    assert [bonus(n) for n in (0, 1, 2, 3, 10, 11, 20, 21, 30, 31, 33)] == [0, 0, 0, 5, 5, 10, 10, 15, 15, 0, 5]


def test_daily_question_is_fixed_and_not_repeated(db, clock, ilya, timur, newcomer, quiz, answer):
    assert quiz.issue(newcomer.id, "day") == []
    seen = set()
    for i in range(30):
        clock.time = MONDAY + i * DAY
        [row] = quiz.issue(ilya.id, "day")
        assert row.section == "1.1"
        assert quiz.issue(ilya.id, "day")[0].token == row.token
        assert answer(timur, row) is None, "чужой вопрос"
        answered, again = answer(ilya, row)
        assert (answered.xp, again) == (10 + bonus(i + 1), False)
        assert answer(ilya, row, right=False)[1] is True
        seen.add(row.number)
    assert len(seen) == 30
    db.move(ilya.id, 0, 5)
    assert quiz.issue(ilya.id, "day")[0].section == "1.1", "сегодняшний вопрос не меняется"
    clock.time += DAY
    assert answer(ilya, row) is None, "вчерашний вопрос закрыт"
    assert quiz.issue(ilya.id, "day")[0].section == "3.2"


def test_wrong_answer_keeps_streak_and_gap_breaks_it(clock, ilya, quiz, answer):
    for i, right in enumerate([True, False, True]):
        clock.time = MONDAY + i * DAY
        row, _ = answer(ilya, quiz.issue(ilya.id, "day")[0], right)
        assert row.streak == i + 1
        assert row.xp == [10, 0, 15][i]
    clock.time += 2 * DAY
    assert quiz.streak(ilya.id, quiz.local(ilya.id)) == 0
    assert answer(ilya, quiz.issue(ilya.id, "day")[0])[0].streak == 1


def test_weekly_blitz_is_shared_ordered_and_survives_restart(db, clock, quiz, ilya, timur, answer, total):
    mine, other = quiz.issue(ilya.id, "week"), quiz.issue(timur.id, "week")
    assert [r.number for r in mine] == [r.number for r in other]
    assert answer(ilya, mine[3]) is None, "вопросы идут по порядку"
    assert answer(ilya, mine[0])[0].xp == 5
    quiz = Quiz(db, clock)  # перезапуск
    for row in quiz.issue(ilya.id, "week")[1:]:
        answer(ilya, row)
    assert total(ilya) == 25
    assert quiz.streak(ilya.id, quiz.local(ilya.id)) == 0
    clock.time += 7 * DAY
    assert answer(timur, other[0]) is None
    following = quiz.issue(ilya.id, "week")
    assert not {r.number for r in mine} & {r.number for r in following}


def test_zone_change_gives_no_second_question(clock, ilya, quiz, answer):
    row = quiz.issue(ilya.id, "day")[0]
    answer(ilya, row)
    assert quiz.set_zone(ilya.id, "Asia/Kamchatka") is True
    clock.time = ms("2027-01-04T13:00:00Z")  # на Камчатке уже вторник
    assert quiz.issue(ilya.id, "day")[0].token == row.token
    clock.time = ms("2027-01-04T21:00:00Z")
    assert quiz.local(ilya.id).zone == "Asia/Kamchatka"
    assert answer(ilya, quiz.issue(ilya.id, "day")[0])[0].streak == 2


def test_legacy_zones_are_migrated_once(db, clock, ilya):
    PreferencesFactory.create_sync(
        person_id=ilya.id, zone="Asia/Dubai", pending="Asia/Kolkata", until_day="2027-01-04", muted=1
    )
    quiz = Quiz(db, clock)
    prefs = quiz.prefs(ilya.id)
    assert (prefs.zone, prefs.pending, prefs.muted) == ("Europe/Samara", "Europe/Moscow", 1)
    quiz.update_prefs(ilya.id, zone="Asia/Dubai")
    assert Quiz(db, clock).prefs(ilya.id).zone == "Asia/Dubai"


def test_deleted_student_gets_no_preferences(db, quiz, ilya):
    db.remove(ilya)
    quiz.update_prefs(ilya.id, last_send="2027-01-04")
    assert quiz.saved_prefs(ilya.id) is None
