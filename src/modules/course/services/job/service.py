from uuid import UUID, uuid4

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from modules.course.models import Job
from modules.course.services.setting.service import SettingService

from .repo import JobRepository


class JobService(SQLAlchemyAsyncRepositoryService[Job, JobRepository]):
    repository_type = JobRepository

    async def of(self, person_id: UUID) -> Job | None:
        return await self.get_one_or_none(person_id=person_id)

    async def drop(self, person_id: UUID) -> None:
        job = await self.of(person_id)
        if not job:
            return
        await self.delete(job.id)
        if job.visible:
            await SettingService(session=self.repository.session).mark_board_dirty()

    async def assign(self, *, person_id: UUID, title: str) -> Job:
        """Новая должность всегда скрыта: согласие на показ относилось к прежней."""
        await self.drop(person_id)
        return await self.create(Job(person_id=person_id, title=title))

    async def toggle(self, *, person_id: UUID, token: str) -> Job | None:
        """None, если кнопка устарела."""
        job = await self.of(person_id)
        if not job or job.token != token:
            return None
        job.visible = not job.visible
        job.token = str(uuid4())
        await SettingService(session=self.repository.session).mark_board_dirty()
        return job

    async def hide_all(self) -> None:
        for job in await self.list(Job.visible.is_(True)):
            job.visible = False
            job.token = str(uuid4())
