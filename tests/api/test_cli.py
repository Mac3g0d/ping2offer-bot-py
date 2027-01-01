import asyncio
import stat

from pathlib import Path

import pytest

from structlog.testing import capture_logs

from cli import execute
from common.enum import SettingKey
from modules.course.services import SettingService
from modules.course.telegram import Sessions
from tests.consts import ALREADY_PAIRED, BOT_USERNAME, NOT_READY, PAIR_COMMAND, PRIVATE_MODE


pytestmark = pytest.mark.usefixtures("cli_database")


@pytest.mark.usefixtures("unpaired")
async def test_pair_before_first_start_is_refused() -> None:
    with capture_logs() as logs:
        code = await execute("pair")

    assert code == 1, "команда завершилась без ошибки"
    assert NOT_READY in logs[-1]["reason"], "нет причины отказа"


@pytest.mark.usefixtures("unpaired")
async def test_pair_gives_code(sessions: Sessions, capsys: pytest.CaptureFixture[str]) -> None:
    async with sessions.begin() as session:
        await SettingService(session=session).put(key=SettingKey.USERNAME, value=BOT_USERNAME)

    code = await execute("pair")

    assert code == 0, "команда завершилась ошибкой"
    assert PAIR_COMMAND in capsys.readouterr().out, "нет команды с кодом"


async def test_pair_refuses_second_teacher(capsys: pytest.CaptureFixture[str]) -> None:
    code = await execute("pair")

    assert code == 0, "команда завершилась ошибкой"
    assert ALREADY_PAIRED in capsys.readouterr().out, "выдан код для второго преподавателя"


async def test_backup_prints_path_of_private_copy(capsys: pytest.CaptureFixture[str]) -> None:
    code = await execute("backup")
    copy = await asyncio.to_thread(Path(capsys.readouterr().out.strip()).stat)

    assert code == 0, "команда завершилась ошибкой"
    assert stat.S_IMODE(copy.st_mode) == PRIVATE_MODE, "копию могут прочитать другие пользователи"
