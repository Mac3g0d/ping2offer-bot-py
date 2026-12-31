"""Настройки из переменных окружения и .env."""

import re
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

TOKEN_FORMAT = re.compile(r"[0-9]+:[A-Za-z0-9_-]{20,}")


class ConfigError(Exception):
    """Ошибка настройки. Текст безопасно показывать в логах."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    token: SecretStr | None = None
    token_file: Path = Path("private/token")
    data_dir: Path = Path("data")
    course_file: Path = Path("course.json")

    @property
    def database(self) -> Path:
        return self.data_dir / "course.sqlite"

    def read_token(self) -> str:
        """TOKEN важнее TOKEN_FILE. Значение никогда не попадает в текст ошибки."""
        if self.token is not None:
            value = self.token.get_secret_value().strip()
        else:
            try:
                value = self.token_file.read_text(encoding="utf-8").strip()
            except OSError:
                raise ConfigError(f"Не удалось прочитать файл с токеном: {self.token_file}") from None
        if not TOKEN_FORMAT.fullmatch(value):
            raise ConfigError("Проверь формат токена")
        return value
