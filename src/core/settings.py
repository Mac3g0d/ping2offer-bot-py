from pydantic import Field
from pydantic_settings import BaseSettings

from core.configuration import Storage, Telegram


class Settings(BaseSettings):
    telegram: Telegram = Field(default_factory=Telegram)
    storage: Storage = Field(default_factory=Storage)


settings = Settings()
