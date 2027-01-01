from typing import Any

from polyfactory import Ignore
from polyfactory.factories.sqlalchemy_factory import SQLAlchemyFactory
from polyfactory.persistence import AsyncPersistenceProtocol

from modules.course.telegram import Sessions


class SessionsPersistence(AsyncPersistenceProtocol[Any]):
    """Сохраняет короткой транзакцией: открытая сессия заблокировала бы базу для бота."""

    def __init__(self, sessions: Sessions) -> None:
        self.sessions = sessions

    async def save(self, data: Any) -> Any:
        return (await self.save_many([data]))[0]

    async def save_many(self, data: list[Any]) -> list[Any]:
        async with self.sessions.begin() as session:
            session.add_all(data)
        return data


class BaseFactory[T](SQLAlchemyFactory[T]):
    __is_base_factory__ = True
    __set_primary_key__ = False
    __set_relationships__ = False
    __check_model__ = False

    sa_orm_sentinel = Ignore()
    created_at = Ignore()
    updated_at = Ignore()
