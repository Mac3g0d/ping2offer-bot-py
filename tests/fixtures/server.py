import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable

import httpx
import pytest

from ping2offer.app import App
from ping2offer.db import Database
from ping2offer.telegram import Telegram
from tests.constants import TOKEN


class Server:
    """Telegram для полного цикла App: отдаёт обновления и останавливает бота, когда они кончились."""

    def __init__(self):
        self.me = {"id": 77, "username": "CourseBot", "can_join_groups": True}
        self.webhook = ""
        self.updates: list[dict] = []
        self.calls: list[tuple[str, dict | None]] = []
        self.app: App | None = None

    async def __call__(self, method: str, payload: dict | None = None):
        self.calls.append((method, payload))
        if method == "getMe":
            return self.me
        if method == "getWebhookInfo":
            return {"url": self.webhook}
        if method == "getUpdates":
            ready = [u for u in self.updates if u["update_id"] >= payload["offset"]]
            if not ready:
                self.app.stop.set()
                await asyncio.sleep(60)  # остановка не ждёт конца долгого запроса
            return ready
        return {"message_id": len(self.calls)}

    def sent(self) -> list[tuple[int, str]]:
        return [(p["chat_id"], p["text"]) for method, p in self.calls if method == "sendMessage"]


@pytest.fixture
def server() -> Server:
    return Server()


@pytest.fixture
def serve(empty_db: Database, server: Server) -> Callable[[], Awaitable[None]]:
    """Запускает App и ждёт его остановки."""

    async def run() -> None:
        server.app = App(empty_db, server)
        async with asyncio.timeout(5):
            await server.app.run()

    return run


@pytest.fixture
async def telegram() -> AsyncIterator[Callable[[Callable], Telegram]]:
    """Клиент Bot API, запросы которого обрабатывает функция теста."""
    clients = []

    def make(handler: Callable[[httpx.Request], httpx.Response]) -> Telegram:
        clients.append(Telegram(TOKEN, transport=httpx.MockTransport(handler)))
        return clients[-1]

    yield make
    for client in clients:
        await client.close()
