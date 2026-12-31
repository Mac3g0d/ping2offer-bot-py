from ping2offer.settings import Settings
from tests.constants import TOKEN


def test_token_from_file_or_environment(workdir, monkeypatch):
    (workdir / "tg").write_text(TOKEN + "\n")
    monkeypatch.setenv("TOKEN_FILE", "tg")
    assert Settings().read_token() == TOKEN
    monkeypatch.setenv("TOKEN", "999:" + "B" * 35)
    assert Settings().read_token().startswith("999:")
    assert "BBB" not in repr(Settings())


def test_dotenv_with_compose_variables(workdir):
    (workdir / ".env").write_text("APP_UID=1000\nDATA_DIR=storage\n")
    assert Settings().database.as_posix() == "storage/course.sqlite"
