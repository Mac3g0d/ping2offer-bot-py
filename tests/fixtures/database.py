import shutil

from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from common.enum import SettingKey
from core.db import build_engine, upgrade_database
from modules.course.program import course
from modules.course.services import SettingService, SetupService
from modules.course.telegram import Sessions
from tests.consts import BOARD_POST, GROUP, MONDAY, TEACHER
from tests.factories import BaseFactory
from tests.factories.base import SessionsPersistence


class FakeClock:
    def __init__(self) -> None:
        self.time = MONDAY

    def __call__(self) -> int:
        return self.time


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def template_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """База после первого запуска, преподаватель привязан, группа подключена. Схему создают миграции, как на сервере."""
    path = tmp_path_factory.mktemp("template") / "course.sqlite"
    engine = build_engine(path)
    await upgrade_database(engine=engine, path=path)
    async with async_sessionmaker(engine).begin() as session:
        await SetupService(session).prepare(course=course, now=MONDAY)
        settings = SettingService(session=session)
        await settings.put(key=SettingKey.OWNER, value=TEACHER)
        await settings.put(key=SettingKey.GROUP, value=GROUP)
        await settings.put(key=SettingKey.POST, value=BOARD_POST)
    await engine.dispose()
    return path


@pytest.fixture(scope="session")
def database_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("data") / "course.sqlite"


@pytest.fixture(scope="session")
def shared_engine(database_path: Path) -> AsyncEngine:
    """Один на прогон: движок хранит скомпилированные запросы, с новым SQLAlchemy компилирует их в каждом тесте."""
    return build_engine(database_path)


@pytest.fixture
async def async_engine(shared_engine: AsyncEngine, template_path: Path, database_path: Path) -> AsyncIterator[AsyncEngine]:
    """Каждый тест начинает со своей копии готовой базы."""
    shutil.copyfile(template_path, database_path)
    yield shared_engine
    await shared_engine.dispose()


@pytest.fixture
async def sessions(async_engine: AsyncEngine) -> Sessions:
    return async_sessionmaker(async_engine, expire_on_commit=False)


@pytest.fixture
async def unpaired(sessions: Sessions) -> None:
    """Возвращает базу к состоянию сразу после установки: без преподавателя и группы."""
    async with sessions.begin() as session:
        settings = SettingService(session=session)
        for key in (SettingKey.OWNER, SettingKey.GROUP, SettingKey.POST):
            await settings.put(key=key, value="")


@pytest.fixture
async def async_session(sessions: Sessions) -> AsyncIterator[AsyncSession]:
    """Открывает транзакцию с блокировкой записи, поэтому вместе с bot_env не используется."""
    async with sessions() as session:
        yield session


@pytest.fixture(autouse=True)
def factory_session(request: pytest.FixtureRequest) -> Iterator[None]:
    if "sessions" in request.fixturenames:
        BaseFactory.__async_persistence__ = SessionsPersistence(request.getfixturevalue("sessions"))
    yield
    BaseFactory.__async_persistence__ = None
