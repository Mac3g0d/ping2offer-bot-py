from collections.abc import Sequence
from dataclasses import replace
from uuid import UUID

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from common.clock import KALININGRAD, calendar, next_month
from common.enum import NominationKind, SettingKey
from modules.course.models import Nomination
from modules.course.nominations import NOMINATIONS
from modules.course.schemas import MonthResults, Points, Score, Winner
from modules.course.services.person.service import PersonService
from modules.course.services.setting.service import SettingService

from .repo import NominationRepository


class NominationService(SQLAlchemyAsyncRepositoryService[Nomination, NominationRepository]):
    """Итог месяца и начисленные за него XP — одни и те же строки.

    Месяц закрывается по Калининграду: там он заканчивается последним.
    """

    repository_type = NominationRepository

    async def first_month(self) -> str:
        return await SettingService(session=self.repository.session).text(SettingKey.AWARDS_FROM)

    async def settle(self, now: int) -> str:
        """Подводит итоги всех закончившихся месяцев, в том числе пропущенных из-за простоя. Возвращает открытый месяц."""
        settings = SettingService(session=self.repository.session)
        month = await settings.text(SettingKey.AWARDS_CURSOR) or await self.first_month()
        end = calendar(ms=now, zone=KALININGRAD).month
        if month >= end:
            return month
        while month < end:
            await self.create_many(
                [Nomination(person_id=w.person_id, month=month, kind=w.kind, xp=w.xp) for w in await self._winners(month)],
            )
            month = next_month(month)
        await settings.put(key=SettingKey.AWARDS_CURSOR, value=month)
        return month

    async def results(self, *, month: str, now: int) -> MonthResults:
        """Итоговый список победителей закрытого месяца или предварительный."""
        closed = month < await self.settle(now)
        if closed:
            winners = [Winner(person_id=row.person_id, kind=row.kind, xp=row.xp) for row in await self.list(month=month)]
        else:
            winners = await self._winners(month)
        aliases = {person.id: person.alias for person in await PersonService(session=self.repository.session).enrolled()}
        named = [replace(winner, alias=aliases[winner.person_id]) for winner in winners if winner.person_id in aliases]
        return MonthResults(closed=closed, winners=named)

    async def history(self, *, person_id: UUID, now: int) -> Sequence[Nomination]:
        await self.settle(now)
        return await self.list(person_id=person_id, order_by=[("month", True), ("kind", False)])

    async def points(self, *, person_id: UUID, month: str, now: int) -> Points:
        await self.settle(now)
        return await self.repository.points(person_id=person_id, month=month)

    async def scores(self, *, month: str | None, now: int) -> list[Score]:
        await self.settle(now)
        return await self.repository.scores(month)

    async def _winners(self, month: str) -> list[Winner]:
        people = {
            NominationKind.FIRST: await self.repository.first_defense(month),
            NominationKind.STREAK: await self.repository.steady(month),
            NominationKind.ACCURACY: await self.repository.accurate(month),
            NominationKind.BLITZ: await self.repository.blitz_experts(month),
            NominationKind.LEADER: await self.repository.xp_leaders(month),
            NominationKind.PROGRESS: await self.repository.progress_leaders(month),
            NominationKind.HELP: await self.repository.helpers(month),
            NominationKind.INTERVIEWS: await self.repository.interview_leaders(month),
        }
        return [Winner(person_id=person_id, kind=kind, xp=NOMINATIONS[kind].xp) for kind, ids in people.items() for person_id in ids]
