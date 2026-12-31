import json

import pytest

from ping2offer.course import Course
from ping2offer.settings import ConfigError
from tests.constants import ROOT


def test_stages_and_ranks(course):
    assert [s.code for s in course.stages] == ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "3.3", "4"]
    assert course.rank(0) == "Trainee"
    assert course.rank(course.interviews) == "Network Engineer"
    assert course.rank(course.employed) == "🎓 Alumni"
    assert course.label(-1) == "Заявка"


@pytest.mark.parametrize("change", ["missing sprint", "extra award", "empty parts"])
def test_broken_course_is_rejected(tmp_path, change):
    data = json.loads((ROOT / "course.json").read_text(encoding="utf-8"))
    if change == "missing sprint":
        data["sprints"].pop()
    elif change == "extra award":
        data["sprints"][0]["awards"].append("Лишняя")
    else:
        data["sprints"][3] = {"name": "Пусто", "parts": [], "awards": []}
    path = tmp_path / "course.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError):
        Course.load(path)
