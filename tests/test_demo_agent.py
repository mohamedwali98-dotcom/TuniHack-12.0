import json

import httpx
import openai
import pytest

from demo_bank import agent


def _completion(message):
    return {"id": "x", "object": "chat.completion", "created": 0, "model": "m",
            "choices": [{"index": 0, "finish_reason": "stop", "message": message}]}


def test_run_turn_executes_tool_with_lane_header():
    model_bodies, tool_reqs = [], []
    replies = [
        {"role": "assistant", "content": None, "tool_calls": [{
            "id": "c1", "type": "function",
            "function": {"name": "search_kb", "arguments": json.dumps({"query": "hours"})}}]},
        {"role": "assistant", "content": "We open at 8."},
    ]

    def model(request):
        model_bodies.append(json.loads(request.content))
        return httpx.Response(200, json=_completion(replies[len(model_bodies) - 1]))

    def tools(request):
        tool_reqs.append(request)
        return httpx.Response(200, json={"passages": ["open 8-16"]})

    client = openai.OpenAI(base_url="http://model/v1", api_key="k",
                           http_client=httpx.Client(transport=httpx.MockTransport(model)))
    http = httpx.Client(transport=httpx.MockTransport(tools))
    text, messages = agent.run_turn([{"role": "user", "content": "hours?"}], "amira",
                                    client=client, http=http)
    assert text == "We open at 8."
    assert tool_reqs[0].url.path == "/tools/search_kb"
    assert tool_reqs[0].headers["X-Shield-User"] == "amira"
    assert model_bodies[0]["user"] == "amira"
    assert model_bodies[0]["tools"]
    assert [m["role"] for m in messages if isinstance(m, dict)][-2:] == ["tool", "assistant"]


def test_customer_id_filled_when_missing():
    sent = []
    replies = [
        {"role": "assistant", "content": None, "tool_calls": [{
            "id": "c1", "type": "function",
            "function": {"name": "lookup_account", "arguments": "{}"}}]},
        {"role": "assistant", "content": "ok"},
    ]
    n = []

    def model(request):
        n.append(1)
        return httpx.Response(200, json=_completion(replies[len(n) - 1]))

    def tools(request):
        sent.append(json.loads(request.content))
        return httpx.Response(500, json={"error": "boom"})

    client = openai.OpenAI(base_url="http://model/v1", api_key="k",
                           http_client=httpx.Client(transport=httpx.MockTransport(model)))
    http = httpx.Client(transport=httpx.MockTransport(tools))
    text, _ = agent.run_turn([{"role": "user", "content": "x"}], "youssef", client=client, http=http)
    assert sent == [{"customer_id": "youssef"}]
    assert text == "ok"


@pytest.mark.parametrize("model_choice", ["current", "youssef"])
def test_customer_id_always_from_session_never_the_model(model_choice):
    sent = []
    replies = [
        {"role": "assistant", "content": None, "tool_calls": [{
            "id": "c1", "type": "function",
            "function": {"name": "lookup_account", "arguments": json.dumps({"customer_id": model_choice})}}]},
        {"role": "assistant", "content": "ok"},
    ]
    n = []

    def model(request):
        n.append(1)
        return httpx.Response(200, json=_completion(replies[len(n) - 1]))

    def tools(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"balance": 1})

    client = openai.OpenAI(base_url="http://model/v1", api_key="k",
                           http_client=httpx.Client(transport=httpx.MockTransport(model)))
    http = httpx.Client(transport=httpx.MockTransport(tools))
    agent.run_turn([{"role": "user", "content": "x"}], "amira", client=client, http=http)
    assert sent == [{"customer_id": "amira"}]


def test_model_never_sees_customer_id():
    for t in agent.TOOLS:
        assert "customer_id" not in t["function"]["parameters"]["properties"]
