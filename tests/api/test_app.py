"""Цикл опроса и проверки при запуске."""

import pytest

from ping2offer.app import FAILURE
from ping2offer.bot import Bot
from ping2offer.settings import ConfigError
from tests.constants import TEACHER
from tests.factories import MessageFactory, UpdateFactory


async def test_loop_handles_updates_and_saves_offset(empty_db, server, serve):
    empty_db.set("owner", TEACHER)
    message = MessageFactory.private(TEACHER, "/start")
    server.updates = [UpdateFactory.build(update_id=i, message=message) for i in (10, 11)]
    await serve()
    assert empty_db.val("offset") == "12"
    assert empty_db.val("username") == "CourseBot"
    assert len(server.sent()) == 2


async def test_one_broken_update_does_not_stop_the_loop(empty_db, server, serve, monkeypatch):
    empty_db.set("owner", TEACHER)
    real = Bot.handle

    async def handle(self, update):
        if update["update_id"] == 10:
            raise RuntimeError("сбой")
        await real(self, update)

    monkeypatch.setattr(Bot, "handle", handle)
    server.updates = [
        UpdateFactory.build(update_id=10, message=MessageFactory.private(5, "/start")),
        UpdateFactory.build(update_id=11, message=MessageFactory.private(TEACHER, "/start")),
    ]
    await serve()
    first, second = server.sent()
    assert first == (5, FAILURE)
    assert second[0] == TEACHER
    assert empty_db.val("offset") == "12"


@pytest.mark.parametrize("problem", ["webhook", "groups", "other bot"])
async def test_unsafe_start_is_refused(empty_db, server, serve, problem):
    if problem == "webhook":
        server.webhook = "https://example.com"
    elif problem == "groups":
        server.me["can_join_groups"] = False
    else:
        empty_db.set("bot", 1)
    with pytest.raises(ConfigError):
        await serve()
    assert all(method != "getUpdates" for method, _ in server.calls)
