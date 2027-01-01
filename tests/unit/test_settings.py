from pathlib import Path

import pytest

from common.exceptions import ConfigError
from core.configuration import Storage, Telegram
from tests.consts import TOKEN


def test_token_is_read_from_dotenv(clean_environment: Path) -> None:
    (clean_environment / ".env").write_text(f"TOKEN={TOKEN}\n")

    telegram = Telegram()

    assert telegram.read_token() == TOKEN, "токен из .env не прочитан"
    assert TOKEN not in repr(telegram), "токен виден в repr"


@pytest.mark.usefixtures("clean_environment")
def test_wrong_token_is_not_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOKEN", "secret-but-wrong")

    with pytest.raises(ConfigError) as error:
        Telegram().read_token()

    assert "secret-but-wrong" not in str(error.value), "токен попал в текст ошибки"


def test_dotenv_may_contain_other_variables(clean_environment: Path) -> None:
    (clean_environment / ".env").write_text("UNKNOWN=1\nDATA_DIR=storage\n")

    assert Storage().database == Path("storage/course.sqlite"), "DATA_DIR из .env не применён"
