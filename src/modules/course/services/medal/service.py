from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from modules.course.models import Medal

from .repo import MedalRepository


class MedalService(SQLAlchemyAsyncRepositoryService[Medal, MedalRepository]):
    repository_type = MedalRepository

    async def add(self, *, topic: str, title: str, task: str) -> bool:
        """False, если медаль за эту тему уже есть."""
        if await self.exists(topic=topic):
            return False
        await self.create(Medal(topic=topic, title=title, task=task))
        return True
