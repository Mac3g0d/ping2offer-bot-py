from pathlib import Path

import pytest


@pytest.fixture
def clean_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Каталог без .env: токен разработчика не влияет на тесты."""
    monkeypatch.chdir(tmp_path)
    for name in ("TOKEN", "DATA_DIR"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path
