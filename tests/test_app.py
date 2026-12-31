"""Настройки, клиент Telegram, цикл опроса и команды."""

import asyncio
import json
import re

import httpx
import pytest
from conftest import ROOT, TEACHER, Chat

from ping2offer import app as app_module
from ping2offer.app import FAILURE, App
from ping2offer.cli import main
from ping2offer.settings import ConfigError, Settings
from ping2offer.telegram import Telegram, TelegramError

TOKEN = "123456:" + "A" * 35


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    """Чистый каталог: .env и токен разработчика не влияют на тесты."""
    monkeypatch.chdir(tmp_path)
    for name in ("TOKEN", "TOKEN_FILE", "DATA_DIR", "COURSE_FILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("COURSE_FILE", str(ROOT / "course.json"))
    return tmp_path


def test_token_from_file_or_environment(workdir, monkeypatch):
    (workdir / "tg").write_text(TOKEN + "\n")
    monkeypatch.setenv("TOKEN_FILE", "tg")
    assert Settings().read_token() == TOKEN
    monkeypatch.setenv("TOKEN", "999:" + "B" * 35)
    assert Settings().read_token().startswith("999:")
    assert "BBB" not in repr(Settings())


def test_dotenv_with_compose_variables(workdir):
    (workdir / ".env").write_text("APP_UID=1000\nDATA_DIR=storage\n")
    assert Settings().database.as_posix() == "storage/course.sqlite"


def test_bad_token_is_not_printed(workdir, monkeypatch, caplog):
    monkeypatch.setenv("TOKEN", "secret-but-wrong")
    assert main(["run"]) == 1
    assert "Проверь формат токена" in caplog.text
    assert "secret-but-wrong" not in caplog.text


def telegram(handler):
    return Telegram(TOKEN, transport=httpx.MockTransport(handler))


async def test_client_sends_json_and_returns_result():
    def handler(request):
        assert request.url.path == f"/bot{TOKEN}/sendMessage"
        assert json.loads(request.content) == {"chat_id": 1}
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 5}})

    api = telegram(handler)
    assert await api("sendMessage", {"chat_id": 1}) == {"message_id": 5}
    await api.close()


async def test_client_errors():
    def handler(request):
        if request.url.path.endswith("limit"):
            body = {"ok": False, "error_code": 429, "description": "Too Many", "parameters": {"retry_after": 7}}
            return httpx.Response(429, json=body)
        if request.url.path.endswith("same"):
            body = {"ok": False, "error_code": 400, "description": "Bad Request: message is not modified"}
            return httpx.Response(400, json=body)
        if request.url.path.endswith("html"):
            return httpx.Response(502, text="<html>")
        raise httpx.ConnectError(f"cannot connect to {request.url}")

    api = telegram(handler)
    errors = {}
    for method in ("limit", "same", "html", "network"):
        with pytest.raises(TelegramError) as e:
            await api(method)
        errors[method] = e.value
        assert TOKEN not in str(e.value)
    await api.close()
    assert (errors["limit"].status, errors["limit"].retry_after) == (429, 7)
    assert errors["same"].unchanged
    assert errors["html"].status is errors["network"].status is None


class Server:
    """Telegram для полного цикла App."""

    def __init__(self, updates=(), **me):
        self.me = {"id": 77, "username": "CourseBot", "can_join_groups": True, **me}
        self.webhook = ""
        self.updates = list(updates)
        self.calls = []
        self.app = None

    async def __call__(self, method, payload=None):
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


async def serve(db, server):
    server.app = App(db, server)
    async with asyncio.timeout(5):
        await server.app.run()


def private(update_id, uid, text):
    message = {"message_id": 1, "chat": {"id": uid, "type": "private"}, "from": {"id": uid}, "text": text}
    return {"update_id": update_id, "message": message}


async def test_loop_handles_updates_and_saves_offset(empty_db):
    empty_db.set("owner", TEACHER)
    server = Server([private(10, TEACHER, "/start"), private(11, TEACHER, "/start")])
    await serve(empty_db, server)
    assert empty_db.val("offset") == "12"
    assert empty_db.val("username") == "CourseBot"
    assert sum(method == "sendMessage" for method, _ in server.calls) == 2


async def test_one_broken_update_does_not_stop_the_loop(empty_db, monkeypatch):
    empty_db.set("owner", TEACHER)
    real = app_module.Bot.handle

    async def handle(self, update):
        if update["update_id"] == 10:
            raise RuntimeError("сбой")
        await real(self, update)

    monkeypatch.setattr(app_module.Bot, "handle", handle)
    server = Server([private(10, 5, "/start"), private(11, TEACHER, "/start")])
    await serve(empty_db, server)
    texts = [(p["chat_id"], p["text"]) for m, p in server.calls if m == "sendMessage"]
    assert texts[0] == (5, FAILURE)
    assert texts[1][0] == TEACHER
    assert empty_db.val("offset") == "12"


@pytest.mark.parametrize("problem", ["webhook", "groups", "other bot"])
async def test_unsafe_start_is_refused(empty_db, problem):
    server = Server(can_join_groups=problem != "groups")
    if problem == "webhook":
        server.webhook = "https://example.com"
    if problem == "other bot":
        empty_db.set("bot", 1)
    with pytest.raises(ConfigError):
        await serve(empty_db, server)
    assert all(method != "getUpdates" for method, _ in server.calls)


async def test_pair_command_binds_teacher(workdir, capsys, course):
    from ping2offer.clock import now_ms
    from ping2offer.db import Database

    assert main(["pair"]) == 1, "бот ещё не запускался"
    db = Database(workdir / "data/course.sqlite", course)
    db.set("username", "CourseBot")
    assert main(["pair"]) == 0
    code = re.search(r"/start \w{32}", capsys.readouterr().out)[0]
    chat = Chat(db)
    chat.time = now_ms()
    await chat.say(TEACHER, code)
    assert db.val("owner") == str(TEACHER)
    db.close()


def test_backup_command_creates_private_file(workdir, capsys):
    assert main(["backup"]) == 0
    [path] = (workdir / "data").glob("backup-*.sqlite")
    assert str(path) in capsys.readouterr().out
    assert path.stat().st_mode & 0o077 == 0
