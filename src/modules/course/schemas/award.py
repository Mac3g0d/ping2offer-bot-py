from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Rule:
    title: str
    xp: int
    rule: str


@dataclass(frozen=True)
class Winner:
    person_id: UUID
    kind: str
    xp: int
    alias: str = ""


@dataclass(frozen=True)
class MonthResults:
    closed: bool
    winners: Sequence[Winner]


@dataclass(frozen=True)
class Points:
    total: int
    monthly: int


@dataclass(frozen=True)
class Score:
    person_id: UUID
    alias: str
    xp: int
