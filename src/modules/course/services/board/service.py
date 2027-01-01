from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from common.text import russian_key, tg_len
from modules.course.consts import BOARD_LIMIT, BOARD_TITLE, SPRINT_MARKS
from modules.course.models import Job, Person
from modules.course.program import course


class BoardService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def names(self, step: int) -> list[str]:
        return (await self._groups())[step]

    async def text(self) -> str:
        """Полная карта или только счётчики, если список имён не помещается в сообщение."""
        groups = await self._groups()
        rows = [BOARD_TITLE, ""]
        if groups[course.employed]:
            rows += ["🎓 Alumni · Трудоустроены", *groups[course.employed], ""]
        if groups[course.interviews]:
            rows += ["💼 Собеседования", ", ".join(groups[course.interviews]), ""]
        for n, sprint in enumerate(course.sprints, 1):
            rows.append(f"{SPRINT_MARKS[n - 1]} {n}. {sprint.name}")
            for step, stage in enumerate(course.stages):
                if stage.sprint != n:
                    continue
                if len(sprint.parts) > 1:
                    rows.append(f"{stage.code} · {stage.topic}")
                if groups[step]:
                    rows.append("  ↳ " + ", ".join(groups[step]))
            rows.append("")
        rows.append("🎖 Награды в личном профиле")
        full = "\n".join(rows)
        if tg_len(full) <= BOARD_LIMIT:
            return full
        counts = [f"{course.label(step)} — {len(group)}" for step, group in enumerate(groups)]
        note = "Список по этапам доступен ученикам в личном чате с ботом."
        return "\n".join([BOARD_TITLE, "", *counts, "", note])

    async def _groups(self) -> list[list[str]]:
        """Подписи по этапам. Должность видна только у трудоустроенных и только с их согласия."""
        visible = and_(Job.person_id == Person.id, Job.visible)
        rows = await self.session.execute(select(Person.step, Person.alias, Job.title).outerjoin(Job, visible).where(Person.step >= 0))
        groups: list[list[str]] = [[] for _ in range(course.employed + 1)]
        for step, alias, title in sorted(rows, key=lambda row: russian_key(row.alias)):
            groups[step].append(f"{alias} — {title}" if title and step == course.employed else alias)
        return groups
