"""Минимальный клиент Telegram Bot API."""

from collections.abc import Awaitable, Callable
from typing import Any

import httpx

type Api = Callable[[str, dict[str, Any]], Awaitable[Any]]

REASONS = {
    400: "Проверь параметры или наличие сообщения",
    401: "Токен отклонён",
    403: "Нет прав для сообщения",
    409: "Проверь второй экземпляр бота и webhook",
    429: "Лимит Telegram",
}


class TelegramError(Exception):
    """Ошибка запроса. Не содержит URL, потому что в нём есть токен."""

    def __init__(self, status: int | None = None, *, unchanged: bool = False, retry_after: int = 0):
        self.status = status
        self.unchanged = unchanged
        self.retry_after = retry_after
        if status is None:
            text = "Не удалось выполнить запрос. Проверь сеть и доступ к API."
        else:
            text = REASONS.get(status, f"Ошибка Telegram {status}")
        super().__init__(text)


class Telegram:
    def __init__(self, token: str, transport: httpx.AsyncBaseTransport | None = None):
        self._client = httpx.AsyncClient(base_url=f"https://api.telegram.org/bot{token}/", transport=transport)

    async def __call__(self, method: str, payload: dict[str, Any] | None = None) -> Any:
        # getUpdates держит соединение до 25 секунд
        timeout = 42 if method == "getUpdates" else 15
        try:
            response = await self._client.post(method, json=payload or {}, timeout=timeout)
            data = response.json()
        except (httpx.HTTPError, ValueError):
            raise TelegramError from None
        if not isinstance(data, dict):
            raise TelegramError
        if not data.get("ok"):
            raise TelegramError(
                data.get("error_code"),
                unchanged="message is not modified" in data.get("description", "").lower(),
                retry_after=data.get("parameters", {}).get("retry_after", 0),
            )
        return data["result"]

    async def close(self) -> None:
        await self._client.aclose()
