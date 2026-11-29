import json

import httpx
import pytest

from defendet.config import Settings
from defendet.helpers.client import HelperClient


def _client(content):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={
            "id": "x", "object": "chat.completion", "created": 0, "model": "m",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": content}}],
        })

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return HelperClient(Settings(), http_client=http), seen


async def test_json_call_parses_object():
    c, seen = _client('{"a": 1}')
    assert await c.json_call("sys", "usr") == {"a": 1}
    assert seen["body"]["temperature"] == 0
    assert seen["body"]["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize("env_key, expected", [("gsk_test", "Bearer gsk_test"), (None, "Bearer ollama")])
async def test_json_call_sends_helper_api_key(monkeypatch, env_key, expected):
    if env_key is None:
        monkeypatch.delenv("HELPER_API_KEY", raising=False)
    else:
        monkeypatch.setenv("HELPER_API_KEY", env_key)
    c, seen = _client('{"a": 1}')
    await c.json_call("sys", "usr")
    assert seen["auth"] == expected


@pytest.mark.parametrize("content", ["[1, 2]", "not json", '"str"', None])
async def test_json_call_rejects_non_object(content):
    c, _ = _client(content)
    with pytest.raises(ValueError):
        await c.json_call("sys", "usr")
