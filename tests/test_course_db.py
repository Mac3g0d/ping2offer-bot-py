import json
import sqlite3

import pytest
from conftest import ILYA, ROOT, TIMUR

from ping2offer.course import Course
from ping2offer.db import Database
from ping2offer.settings import ConfigError
from ping2offer.text import tg_len


def test_stages_and_ranks(course):
    assert [s.code for s in course.stages] == ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "3.3", "4"]
    assert course.rank(0) == "Trainee"
    assert course.rank(course.interviews) == "Network Engineer"
    assert course.rank(course.employed) == "🎓 Alumni"
    assert course.label(-1) == "Заявка"


@pytest.mark.parametrize("change", ["missing sprint", "extra award", "empty parts"])
def test_broken_course_is_rejected(tmp_path, change):
    data = json.loads((ROOT / "course.json").read_text(encoding="utf-8"))
    if change == "missing sprint":
        data["sprints"].pop()
    elif change == "extra award":
        data["sprints"][0]["awards"].append("Лишняя")
    else:
        data["sprints"][3] = {"name": "Пусто", "parts": [], "awards": []}
    path = tmp_path / "course.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError):
        Course.load(path)


def test_move_checks_revision_and_bounds(db, course):
    assert db.move(ILYA, 0, 1)
    assert not db.move(ILYA, 0, 2), "повтор старой кнопки"
    assert not db.move(ILYA, 1, course.employed + 1)
    assert not db.move(ILYA, 1, None)
    assert db.person(ILYA)["step"] == 1


def test_leaving_employment_drops_job(db, course):
    db.move(ILYA, 0, course.employed)
    db.run("INSERT INTO jobs(person,title,token) VALUES(1,'NOC Engineer','t')")
    db.move(ILYA, 1, course.interviews)
    assert db.job(ILYA) is None


def test_collection_badges(db):
    for i in range(6):
        db.add_medal(f"Тема {i}", "Название", "Задача")
    medals = [r["id"] for r in db.all("SELECT id FROM medals")]
    for count, medal in enumerate(medals, 1):
        assert db.award(ILYA, medal)
        assert not db.award(ILYA, medal)
        badges = {r["title"] for r in db.all("SELECT title FROM badges WHERE person=1")}
        assert ("🥉 Коллекционер" in badges) == (count >= 3)
        assert ("🥈 Энтузиаст" in badges) == (count >= 5)
        assert ("💎 Полная коллекция" in badges) == (count == len(medals))


def test_deleting_student_removes_everything(db):
    db.award(ILYA, 1)
    db.run("INSERT INTO shares VALUES(1,1)")
    db.run("INSERT INTO gratitude VALUES(2,1,'2027-01')")
    db.run("DELETE FROM people WHERE id=1")
    for table in ("earned", "shares", "gratitude", "events"):
        assert not db.all(f"SELECT * FROM {table}")  # noqa: S608


def test_transaction_rolls_back(db):
    with pytest.raises(RuntimeError), db.tx():
        db.set("group", 1)
        raise RuntimeError
    assert db.val("group") == "-100"


def test_board_lists_stages_and_hides_pending(db):
    board = db.board()
    assert "1.1 · " in board
    assert "  ↳ Илья" in board
    assert "  ↳ Тимур" in board
    assert "Тест" not in board
    assert board.count("↳") == 2


def test_large_group_falls_back_to_counts(db):
    for i in range(10, 360):
        db.run("INSERT INTO people(id,alias,step) VALUES(?,?,0)", i, f"Ученик номер {i} 🙂")
    board = db.board()
    assert tg_len(board) <= 4000
    assert "— 351" in board


def test_course_structure_is_locked_after_enrollment(tmp_path, course):
    path = tmp_path / "course.sqlite"
    db = Database(path, course)
    db.run("INSERT INTO people(id,alias,step) VALUES(1,'Илья',0)")
    db.close()
    changed = course.model_copy(deep=True)
    changed.sprints[0].parts.append("Новая тема")
    changed.sprints[0].awards.append("Новая тема")
    changed = Course.model_validate(changed.model_dump())
    with pytest.raises(ConfigError, match="перенос этапов"):
        Database(path, changed)
    Database(path, course).close()


def test_backup_is_a_working_copy(tmp_path, db):
    db.move(TIMUR, 0, 7)
    path = tmp_path / "backup.sqlite"
    db.backup(path)
    copy = sqlite3.connect(path)
    assert copy.execute("SELECT step FROM people WHERE id=2").fetchone() == (7,)
    copy.close()
