import sqlite3

import pytest

from ping2offer.course import Course
from ping2offer.db import Database, copy_database, make_engine
from ping2offer.migrate import upgrade
from ping2offer.models import EarnedMedal, Event, Thanks
from ping2offer.settings import ConfigError
from ping2offer.text import tg_len
from tests.constants import ILYA
from tests.factories import EarnedMedalFactory, EventFactory, JobFactory, MedalFactory, PersonFactory, ThanksFactory


def test_ids_are_uuid7_in_creation_order(db):
    people = PersonFactory.create_batch_sync(5)
    assert {p.id.version for p in people} == {7}
    assert [p.id for p in people] == sorted(p.id for p in people)


def test_move_checks_revision_and_bounds(db, course, ilya):
    assert db.move(ilya.id, 0, 1)
    assert not db.move(ilya.id, 0, 2), "повтор старой кнопки"
    assert not db.move(ilya.id, 1, course.employed + 1)
    assert not db.move(ilya.id, 1, None)
    assert db.person(ILYA).step == 1


def test_leaving_employment_drops_job(db, course, alumnus):
    JobFactory.create_sync(person_id=alumnus.id)
    db.move(alumnus.id, alumnus.revision, course.interviews)
    assert db.job(alumnus.id) is None


def test_collection_badges(db, ilya):
    MedalFactory.create_batch_sync(6)
    medals = [medal for medal, _ in db.collection(None)]
    for count, medal in enumerate(medals, 1):
        assert db.award(ilya.id, medal.id)
        assert not db.award(ilya.id, medal.id)
        badges = db.badges(ilya.id)
        assert ("🥉 Коллекционер" in badges) == (count >= 3)
        assert ("🥈 Энтузиаст" in badges) == (count >= 5)
        assert ("💎 Полная коллекция" in badges) == (count == len(medals))


def test_deleting_student_removes_everything(db, ilya, timur, medal):
    EarnedMedalFactory.create_sync(person_id=ilya.id, medal_id=medal.id, shared=True)
    EventFactory.create_sync(person_id=ilya.id)
    ThanksFactory.create_sync(actor_id=timur.id, helper_id=ilya.id)
    db.remove(ilya)
    assert [db.count(model) for model in (EarnedMedal, Event, Thanks)] == [0, 0, 0]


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
        PersonFactory.create_sync(alias=f"Ученик номер {i} 🙂")
    board = db.board()
    assert tg_len(board) <= 4000
    assert "— 351" in board


def test_course_structure_is_locked_after_enrollment(db, course):
    changed = course.model_copy(deep=True)
    changed.sprints[0].parts.append("Новая тема")
    changed.sprints[0].awards.append("Новая тема")
    changed = Course.model_validate(changed.model_dump())
    with pytest.raises(ConfigError, match="перенос этапов"):
        Database(db.engine, changed)
    Database(db.engine, course)


def test_backup_is_a_working_copy(tmp_path, db, timur):
    db.move(timur.id, 0, 7)
    copy_database(db.engine, tmp_path / "backup.sqlite")
    engine = make_engine(tmp_path / "backup.sqlite")
    upgrade(engine)
    copy = Database(engine, db.course)
    assert copy.person(timur.telegram_id).step == 7
    copy.close()


def test_foreign_keys_are_enforced(db, ilya, medal):
    db.award(ilya.id, medal.id)
    with db.engine.connect() as connection, pytest.raises(sqlite3.IntegrityError):
        connection.connection.driver_connection.execute("DELETE FROM medal")
