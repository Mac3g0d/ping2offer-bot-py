import json

from pathlib import Path

import pytest

from common.exceptions import ConfigError
from modules.course.bank import BANK
from modules.course.consts import FINAL_RANK, GRADUATE_RANK, RANKS
from modules.course.program import course
from modules.course.schemas import Course, Streak


def test_stages_follow_program() -> None:
    assert [stage.code for stage in course.stages] == list(RANKS), "коды этапов не совпали с рангами"
    assert course.rank(course.interviews) == FINAL_RANK, "неверный ранг на собеседованиях"
    assert course.rank(course.employed) == GRADUATE_RANK, "неверный ранг после трудоустройства"


@pytest.mark.parametrize(
    "sprints",
    [
        course.model_dump()["sprints"][:3],
        [*course.model_dump()["sprints"][:3], {"name": "Пусто", "parts": [], "awards": []}],
        [*course.model_dump()["sprints"][:3], {"name": "Лишняя награда", "parts": ["a"], "awards": ["b", "c"]}],
    ],
    ids=["missing sprint", "empty parts", "extra award"],
)
def test_broken_course_is_rejected(tmp_path: Path, sprints: list[dict[str, object]]) -> None:
    path = tmp_path / "course.json"
    path.write_text(json.dumps({"sprints": sprints}), encoding="utf-8")

    with pytest.raises(ConfigError, match="Проверь четыре спринта"):
        Course.load(path)


def test_questions_are_unique() -> None:
    prompts = [row[0] for rows in BANK.values() for row in rows]

    assert len(set(prompts)) == len(prompts), "вопросы в банке повторяются"


@pytest.mark.parametrize(
    ("days", "bonus"),
    [(0, 0), (1, 0), (2, 0), (3, 5), (10, 5), (11, 10), (20, 10), (21, 15), (30, 15), (31, 0), (33, 5)],
)
def test_streak_bonus_cycle(days: int, bonus: int) -> None:
    assert Streak(days).bonus == bonus, f"неверный бонус за {days} дн."
