import secrets

from typing import Any

from advanced_alchemy.filters import LimitOffset
from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from modules.course.bank import BANK
from modules.course.consts import BLITZ_MEMORY_WEEKS, BLITZ_SIZE, COMMON_SECTION
from modules.course.models import BlitzSet

from .repo import BlitzSetRepository


class BlitzSetService(SQLAlchemyAsyncRepositoryService[BlitzSet, BlitzSetRepository]):
    repository_type = BlitzSetRepository

    async def items(self, week: str) -> list[dict[str, Any]]:
        """Общие для группы вопросы недели. Набор сохраняется вместе с текстом."""
        saved = await self.get_one_or_none(week=week)
        if saved:
            return saved.items
        earlier = await self.list(
            BlitzSet.week < week,
            LimitOffset(limit=BLITZ_MEMORY_WEEKS, offset=0),
            order_by=("week", True),
        )
        recent = {item["index"] for blitz in earlier for item in blitz.items}
        order = list(range(len(BANK[COMMON_SECTION])))
        secrets.SystemRandom().shuffle(order)
        order.sort(key=recent.__contains__)
        items = [{"index": i, "q": BANK[COMMON_SECTION][i]} for i in order[:BLITZ_SIZE]]
        await self.create(BlitzSet(week=week, items=items))
        return items
