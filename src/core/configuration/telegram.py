import re

from typing import Final

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from common.exceptions.exc import ConfigError


TOKEN_FORMAT: Final = re.compile(r"[0-9]+:[A-Za-z0-9_-]{20,}")


class Telegram(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True)

    TOKEN: SecretStr = Field(default=SecretStr(""))

    def read_token(self) -> str:
        """Бросает ConfigError, если токена нет или формат неверный. Само значение в текст ошибки не попадает."""
        value = self.TOKEN.get_secret_value().strip()
        if not TOKEN_FORMAT.fullmatch(value):
            msg = "Укажи в переменной TOKEN токен из BotFather"
            raise ConfigError(msg)
        return value
