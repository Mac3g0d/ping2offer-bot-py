"""Команды run, pair и backup."""

import re

from ping2offer.cli import main, open_database
from ping2offer.models import Person
from ping2offer.settings import Settings


def test_bad_token_is_not_printed(workdir, monkeypatch, caplog):
    monkeypatch.setenv("TOKEN", "secret-but-wrong")
    assert main(["run"]) == 1
    assert "Проверь формат токена" in caplog.text
    assert "secret-but-wrong" not in caplog.text


def test_pair_command_saves_code(workdir, capsys):
    assert main(["pair"]) == 1, "бот ещё не запускался"
    db = open_database(Settings())
    db.set("username", "CourseBot")
    assert main(["pair"]) == 0
    code = re.search(r"/start (\w{32})", capsys.readouterr().out)[1]
    assert db.val("pair") == code
    db.close()


def test_backup_command_creates_private_file(workdir, capsys):
    assert main(["backup"]) == 0
    [path] = (workdir / "data").glob("backup-*.sqlite")
    assert str(path) in capsys.readouterr().out
    assert path.stat().st_mode & 0o077 == 0


def test_first_command_upgrades_legacy_database(legacy_file):
    db = open_database(Settings())
    assert db.count(Person) == 3
    db.close()
    [copy] = legacy_file.parent.glob("backup-*-before-*.sqlite")
    assert copy.stat().st_mode & 0o077 == 0
    open_database(Settings()).close()
    assert len(list(legacy_file.parent.glob("backup-*"))) == 1, "повторный запуск ничего не переносит"
