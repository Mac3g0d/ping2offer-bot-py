from pathlib import Path

import pytest

import cli

from core.settings import settings
from modules.course.telegram import Sessions


@pytest.fixture
def cli_database(sessions: Sessions, database_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Команды работают с базой теста."""
    monkeypatch.setattr(cli, "engine", sessions.kw["bind"])
    monkeypatch.setattr(cli, "sessions", sessions)
    monkeypatch.setattr(settings.storage, "DATA_DIR", database_path.parent)
