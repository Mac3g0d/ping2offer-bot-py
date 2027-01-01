from advanced_alchemy.base import convention
from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    __abstract__ = True

    metadata = MetaData(naming_convention=convention)
