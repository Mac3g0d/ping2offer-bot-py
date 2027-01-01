from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from common.exceptions import ConfigError
from modules.course.consts import FINAL_RANK, GRADUATE_RANK, RANKS


@dataclass(frozen=True)
class Stage:
    sprint: int
    topic: str
    award: str
    code: str


class Sprint(BaseModel):
    name: str
    parts: list[str] = Field(min_length=1)
    awards: list[str]

    @model_validator(mode="after")
    def same_length(self) -> Self:
        if len(self.parts) != len(self.awards):
            msg = "количество parts и awards должно совпадать"
            raise ValueError(msg)
        return self


class Course(BaseModel):
    """Шаги ученика: -1 заявка, 0..N-1 этапы, N собеседования, N+1 работа."""

    model_config = ConfigDict(frozen=True)

    sprints: list[Sprint] = Field(min_length=4, max_length=4)
    medals: list[tuple[str, str, str]] = Field(default=[])

    @classmethod
    def load(cls, path: Path) -> Self:
        """Бросает ConfigError, если файла нет или его структура неверна."""
        try:
            return cls.model_validate_json(path.read_text(encoding="utf-8"))
        except OSError:
            msg = f"Не удалось прочитать программу курса: {path}"
            raise ConfigError(msg) from None
        except ValidationError as e:
            msg = f"Проверь четыре спринта и достижения для каждой части в {path}.\n{e}"
            raise ConfigError(msg) from None

    @cached_property
    def stages(self) -> tuple[Stage, ...]:
        return tuple(
            Stage(sprint=n, topic=topic, award=award, code=str(n) if len(sprint.parts) == 1 else f"{n}.{i}")
            for n, sprint in enumerate(self.sprints, 1)
            for i, (topic, award) in enumerate(zip(sprint.parts, sprint.awards, strict=True), 1)
        )

    @property
    def codes(self) -> str:
        return ",".join(stage.code for stage in self.stages)

    @property
    def interviews(self) -> int:
        return len(self.stages)

    @property
    def employed(self) -> int:
        return len(self.stages) + 1

    def has_step(self, step: int | None) -> bool:
        return step is not None and 0 <= step <= self.employed

    def code(self, step: int) -> str | None:
        return self.stages[step].code if 0 <= step < len(self.stages) else None

    def rank(self, step: int) -> str:
        if step < 0:
            return ""
        if step == self.employed:
            return GRADUATE_RANK
        if step == self.interviews:
            return FINAL_RANK
        stage = self.stages[step]
        return RANKS.get(stage.code, stage.topic)

    def rank_line(self, step: int) -> str:
        if step < 0:
            return ""
        return self.rank(step) if step == self.employed else "Ранг · " + self.rank(step)

    def label(self, step: int) -> str:
        if step < 0:
            return "Заявка"
        if step == self.employed:
            return "🏆 Трудоустроен"
        if step == self.interviews:
            return "💼 Собеседования"
        return f"{self.stages[step].code} · {self.stages[step].topic}"
