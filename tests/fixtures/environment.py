from pathlib import Path

import pytest

from tests.constants import ROOT


@pytest.fixture
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Чистый каталог: .env и токен разработчика не влияют на тесты."""
    monkeypatch.chdir(tmp_path)
    for name in ("TOKEN", "TOKEN_FILE", "DATA_DIR", "COURSE_FILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("COURSE_FILE", str(ROOT / "course.json"))
    return tmp_path
