"""Фабрики обновлений Telegram Bot API."""

from itertools import count
from typing import Any, NotRequired, TypedDict

from polyfactory import Ignore, Use
from polyfactory.factories import TypedDictFactory

_updates = count(1)


class User(TypedDict):
    id: int
    first_name: str
    last_name: NotRequired[str]
    username: NotRequired[str]


# Вложенные объекты описаны как dict: TypedDict фабрика пересобрала бы, добавив случайные необязательные поля.
Message = TypedDict(
    "Message",
    {"message_id": int, "chat": dict[str, Any], "from": dict[str, Any], "text": str},
)


class Callback(TypedDict):
    id: str
    data: str
    message: dict[str, Any]


class Update(TypedDict):
    update_id: int
    message: NotRequired[dict[str, Any]]
    callback_query: NotRequired[dict[str, Any]]


class UserFactory(TypedDictFactory[User]):
    first_name = "Илья"
    last_name = Ignore()
    username = Ignore()


class MessageFactory(TypedDictFactory[Message]):
    """Сообщение. По умолчанию — в личном чате с ботом."""

    message_id = 73
    text = "/start"

    @classmethod
    def private(cls, uid: int, text: str, **extra: Any) -> dict[str, Any]:
        return cls._write(uid, {"id": uid, "type": "private"}, text, extra)

    @classmethod
    def group(cls, uid: int, chat: int, text: str, **extra: Any) -> dict[str, Any]:
        return cls._write(uid, {"id": chat, "type": "supergroup", "title": "Сети"}, text, extra)

    @classmethod
    def _write(cls, uid: int, chat: dict[str, Any], text: str, extra: dict[str, Any]) -> dict[str, Any]:
        sender = extra.pop("from", None) or UserFactory.build(id=uid)
        return {**cls.build(chat=chat, text=text, **{"from": sender}), **extra}


class CallbackFactory(TypedDictFactory[Callback]):
    """Нажатие кнопки в личном чате."""

    id = "cb"

    @classmethod
    def press(cls, uid: int, data: str, **sender: Any) -> dict[str, Any]:
        message = {"message_id": 59, "chat": {"type": "private", "id": uid}}
        return {**cls.build(data=data, message=message), "from": UserFactory.build(id=uid, **sender)}


class UpdateFactory(TypedDictFactory[Update]):
    update_id = Use(lambda: next(_updates))
    message = Ignore()
    callback_query = Ignore()
