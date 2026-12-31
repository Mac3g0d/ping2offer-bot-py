"""Фабрики моделей. `create_sync` сохраняет запись в базу текущего теста, её подключает фикстура `empty_db`."""

from itertools import count
from typing import Any

from advanced_alchemy.base import AdvancedDeclarativeBase
from polyfactory import Ignore, Use
from polyfactory.factories.sqlalchemy_factory import SQLAlchemyFactory
from polyfactory.persistence import SyncPersistenceProtocol

from ping2offer.db import Database
from ping2offer.models import EarnedMedal, Event, Job, Medal, Person, Preferences, Thanks

_numbers = count(1000)


class DatabasePersistence(SyncPersistenceProtocol[Any]):
    """Сохраняет через Database.tx(), чтобы фабрики и код бота работали с одной базой."""

    def __init__(self, db: Database):
        self.db = db

    def save(self, data: Any) -> Any:
        return self.save_many([data])[0]

    def save_many(self, data: list[Any]) -> list[Any]:
        with self.db.tx() as session:
            session.add_all(data)
        return data


class ModelFactory[T: AdvancedDeclarativeBase](SQLAlchemyFactory[T]):
    __is_base_factory__ = True
    __set_primary_key__ = False  # UUIDv7 выдаёт модель
    __set_relationships__ = False
    __check_model__ = False

    sa_orm_sentinel = Ignore()


class AuditFactory[T: AdvancedDeclarativeBase](ModelFactory[T]):
    __is_base_factory__ = True

    created_at = Ignore()
    updated_at = Ignore()


class PersonFactory(AuditFactory[Person]):
    telegram_id = Use(lambda: next(_numbers))
    alias = Use(lambda: f"Ученик {next(_numbers)}")
    step = 0
    revision = 0


class JobFactory(ModelFactory[Job]):
    title = "Network Engineer"
    visible = False


class MedalFactory(ModelFactory[Medal]):
    topic = Use(lambda: f"Тема {next(_numbers)}")
    title = "Название"
    task = "Задача"


class EarnedMedalFactory(AuditFactory[EarnedMedal]):
    shared = False


class EventFactory(AuditFactory[Event]):
    kind = "stage"
    detail = "0"


class PreferencesFactory(ModelFactory[Preferences]):
    zone = "Europe/Moscow"
    pending = None
    until_day = None
    joined_day = None
    muted = 0
    last_send = None
    attempt = 0
    tries = 0


class ThanksFactory(ModelFactory[Thanks]):
    month = "2027-01"
