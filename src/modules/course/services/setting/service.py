from typing import Any
from uuid import uuid4

from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from common.enum import SettingKey
from modules.course.models import Setting

from .repo import SettingRepository


class SettingService(SQLAlchemyAsyncRepositoryService[Setting, SettingRepository]):
    repository_type = SettingRepository

    async def text(self, key: SettingKey) -> str:
        setting = await self.get_one_or_none(key=key)
        return setting.value if setting else ""

    async def number(self, key: SettingKey) -> int:
        return int(await self.text(key) or 0)

    async def put(self, *, key: SettingKey, value: Any) -> None:
        setting = await self.get_one_or_none(key=key)
        if setting:
            setting.value = str(value)
        else:
            await self.create(Setting(key=key, value=str(value)))

    async def put_default(self, *, key: SettingKey, value: Any) -> None:
        if not await self.text(key):
            await self.put(key=key, value=value)

    async def mark_board_dirty(self) -> None:
        """Новая метка при каждом изменении: изменение во время отправки карты не потеряется."""
        await self.put(key=SettingKey.DIRTY, value=uuid4().hex)
