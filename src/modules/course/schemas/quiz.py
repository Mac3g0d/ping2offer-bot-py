from dataclasses import dataclass

from modules.course.consts import BLITZ_SIZE, STREAK_BONUSES, STREAK_CYCLE_DAYS
from modules.course.models import Question


@dataclass(frozen=True)
class Blitz:
    n: int
    correct: int
    xp: int

    @property
    def done(self) -> bool:
        return self.n >= BLITZ_SIZE


@dataclass(frozen=True)
class Streak:
    days: int

    @property
    def cycle_day(self) -> int:
        return (self.days - 1) % STREAK_CYCLE_DAYS + 1

    @property
    def bonus(self) -> int:
        """Прибавка к XP за день серии. Цикл длится 30 дней."""
        if self.days <= 0:
            return 0
        return next((xp for after, xp in STREAK_BONUSES if self.cycle_day > after), 0)


@dataclass(frozen=True)
class DailyTotals:
    answered: int
    correct: int
    best_streak: int


@dataclass(frozen=True)
class Answer:
    question: Question
    repeated: bool


@dataclass(frozen=True)
class Mistakes:
    count: int
    question: Question | None
