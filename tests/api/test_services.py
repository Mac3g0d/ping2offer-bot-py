from contextlib import suppress
from pathlib import Path

import pytest

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from common.enum import SettingKey
from common.exceptions import ConfigError
from common.text import tg_len
from core.db import build_engine, copy_database
from modules.course.consts import BOARD_LIMIT, COLLECTION_BADGES, FULL_COLLECTION_BADGE
from modules.course.models import EarnedMedal, Event, Job, Medal, Person, Thanks
from modules.course.program import course
from modules.course.schemas import Course
from modules.course.services import (
    BadgeService,
    BoardService,
    EarnedMedalService,
    JobService,
    MedalService,
    PersonService,
    SettingService,
    SetupService,
)
from modules.course.telegram import Sessions
from tests.consts import GROUP, MONDAY
from tests.factories import EventFactory, PersonFactory, ThanksFactory


async def test_ids_follow_creation_order(person_factory: PersonFactory, sessions: Sessions) -> None:
    people = await person_factory.create_batch_async(5)

    assert sessions, "база не готова"
    assert [person.id for person in people] == sorted(person.id for person in people), "ID не возрастают"


async def test_move_saves_step(ilya: Person, async_session: AsyncSession) -> None:
    moved = await PersonService(session=async_session).move(person_id=ilya.id, revision=ilya.revision, step=1)

    assert moved, "этап не изменён"
    assert (await async_session.get_one(Person, ilya.id)).step == 1, "сохранён не тот этап"


@pytest.mark.parametrize(("revision", "step"), [(5, 2), (0, course.employed + 1), (0, -1), (0, None), (0, 0)])
async def test_move_rejects_stale_or_wrong_step(ilya: Person, async_session: AsyncSession, revision: int, step: int | None) -> None:
    moved = await PersonService(session=async_session).move(person_id=ilya.id, revision=revision, step=step)

    assert not moved, "принят устаревший или неверный этап"


async def test_leaving_employment_drops_job(hidden_job: Job, alumnus: Person, async_session: AsyncSession) -> None:
    await PersonService(session=async_session).move(person_id=alumnus.id, revision=0, step=course.interviews)

    assert await JobService(session=async_session).get_one_or_none(id=hidden_job.id) is None, "должность осталась"


@pytest.mark.parametrize("size", [1, 3, 5, 10])
async def test_collection_badges(ilya: Person, async_session: AsyncSession, size: int) -> None:
    medals = MedalService(session=async_session)
    for i in range(10):
        await medals.add(topic=f"Тема {i}", title="Название", task="Задача")
    service = EarnedMedalService(session=async_session)
    expected = sorted(title for limit, title in COLLECTION_BADGES if size >= limit)

    for medal in (await medals.list())[:size]:
        await service.award(person_id=ilya.id, medal_id=medal.id)

    assert sorted(await BadgeService(session=async_session).titles(ilya.id)) == expected, "неверные знаки"


async def test_full_collection_badge(ilya: Person, async_session: AsyncSession) -> None:
    service = EarnedMedalService(session=async_session)

    for medal in await MedalService(session=async_session).list():
        await service.award(person_id=ilya.id, medal_id=medal.id)

    assert FULL_COLLECTION_BADGE in await BadgeService(session=async_session).titles(ilya.id), "нет знака за всю коллекцию"


async def test_medal_is_awarded_once(earned_medal: EarnedMedal, async_session: AsyncSession) -> None:
    service = EarnedMedalService(session=async_session)

    repeated = await service.award(person_id=earned_medal.person_id, medal_id=earned_medal.medal_id)

    assert not repeated, "медаль выдана дважды"


async def test_removing_student_removes_everything(
    timur: Person,
    earned_medal: EarnedMedal,
    event_factory: EventFactory,
    thanks_factory: ThanksFactory,
    sessions: Sessions,
) -> None:
    await event_factory.create_async(person_id=earned_medal.person_id)
    await thanks_factory.create_async(actor_id=timur.id, helper_id=earned_medal.person_id)

    async with sessions.begin() as session:
        await PersonService(session=session).remove(earned_medal.person_id)

    async with sessions.begin() as session:
        for model in (EarnedMedal, Event, Thanks):
            assert await session.scalar(select(func.count()).select_from(model)) == 0, f"остались записи {model.__name__}"


async def test_foreign_keys_are_enforced(earned_medal: EarnedMedal, async_session: AsyncSession) -> None:
    medal = await async_session.get_one(Medal, earned_medal.medal_id)
    await async_session.delete(medal)

    with pytest.raises(IntegrityError):
        await async_session.flush()


async def test_failed_transaction_is_rolled_back(sessions: Sessions) -> None:
    with suppress(RuntimeError):
        async with sessions.begin() as session:
            await SettingService(session=session).put(key=SettingKey.GROUP, value=1)
            raise RuntimeError

    async with sessions.begin() as session:
        assert await SettingService(session=session).number(SettingKey.GROUP) == GROUP, "изменение не отменено"


async def test_board_lists_students_and_hides_applications(
    ilya: Person,
    timur: Person,
    newcomer: Person,
    async_session: AsyncSession,
) -> None:
    board = await BoardService(async_session).text()

    assert f"  ↳ {ilya.alias}" in board, "нет ученика этапа 1.1"
    assert f"  ↳ {timur.alias}" in board, "нет ученика этапа 3.3"
    assert newcomer.alias not in board, "видна неподтверждённая заявка"


async def test_large_group_falls_back_to_counts(crowd: list[Person], async_session: AsyncSession) -> None:
    board = await BoardService(async_session).text()

    assert tg_len(board) <= BOARD_LIMIT, "карта не поместится в сообщение"
    assert crowd[0].alias not in board, "список имён не свёрнут"


async def test_course_structure_is_locked_after_enrollment(ilya: Person, async_session: AsyncSession) -> None:
    data = course.model_dump()
    data["sprints"][0]["parts"].append("Новая тема")
    data["sprints"][0]["awards"].append("Новая тема")

    with pytest.raises(ConfigError, match="перенос этапов"):
        await SetupService(async_session).prepare(course=Course.model_validate(data), now=MONDAY)

    assert ilya.step >= 0, "ученик не зачислен"


@pytest.mark.usefixtures("sessions")
async def test_backup_is_a_working_private_copy(ilya: Person, database_path: Path, tmp_path: Path) -> None:
    target = tmp_path / "backup.sqlite"

    await copy_database(source=database_path, target=target)

    engine = build_engine(target)
    async with engine.connect() as connection:
        aliases = (await connection.scalars(select(Person.alias))).all()
    await engine.dispose()
    assert aliases == [ilya.alias], "в копии другие данные"
    assert target.stat().st_mode & 0o077 == 0, "копию могут прочитать другие пользователи"
