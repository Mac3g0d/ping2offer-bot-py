import json

import httpx
import pytest

from ping2offer.telegram import TelegramError
from tests.constants import TOKEN


async def test_client_sends_json_and_returns_result(telegram):
    def handler(request):
        assert request.url.path == f"/bot{TOKEN}/sendMessage"
        assert json.loads(request.content) == {"chat_id": 1}
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 5}})

    api = telegram(handler)
    assert await api("sendMessage", {"chat_id": 1}) == {"message_id": 5}


async def test_client_errors(telegram):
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
    assert (errors["limit"].status, errors["limit"].retry_after) == (429, 7)
    assert errors["same"].unchanged
    assert errors["html"].status is errors["network"].status is None
