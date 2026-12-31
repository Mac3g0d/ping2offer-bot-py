from ping2offer.quiz import Quiz
from tests.constants import DAY, ms


def test_missed_months_are_settled_after_downtime(db, clock, ilya, awards, kinds):
    awards.confirm(ilya.id, "2027-01", 1)
    clock.time = ms("2027-04-10T12:00:00Z")
    Quiz(db, clock)
    Quiz(db, clock)
    assert kinds(ilya.id) == ["interviews"]
    assert awards.cursor == "2027-04"
    assert not awards.confirm(ilya.id, "2027-01", 5), "закрытый месяц не меняется"


def test_accuracy_and_streak(clock, ilya, timur, quiz, answer, kinds):
    clock.time = ms("2027-02-01T10:00:00Z")
    for i in range(28):
        for person in (ilya, timur):
            row = quiz.issue(person.id, "day")[0]
            answer(person, row, right=person == ilya or i >= 5)
        clock.time += DAY
    assert {"accuracy", "streak", "leader"} <= set(kinds(ilya.id))
    assert set(kinds(timur.id)) == {"streak"}


def test_four_perfect_blitzes(clock, ilya, timur, quiz, awards, answer):
    for week in range(4):
        for person in (ilya, timur):
            for row in quiz.issue(person.id, "week"):
                answer(person, row, right=person == ilya or week > 0)
        clock.time += 7 * DAY
    _, winners = awards.results("2027-01")
    assert [w.person_id for w in winners if w.kind == "blitz"] == [ilya.id]
