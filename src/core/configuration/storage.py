from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from core.consts import PROJECT_ROOT


class Storage(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    DATA_DIR: Path = Field(default=Path("data"))
    COURSE_FILE: Path = Field(default=PROJECT_ROOT / "src" / "core" / "course.json")

    @property
    def database(self) -> Path:
        return self.DATA_DIR / "course.sqlite"
