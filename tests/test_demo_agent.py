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
    assert tool_reqs[0].headers["X-Defendet-User"] == "amira"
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


def test_out_of_steps_asks_once_more_without_tools_and_returns_that_answer():
    """Rehearsal 29 Nov: the model searched the KB six times and the customer got an empty answer."""
    bodies = []
    search = {"role": "assistant", "content": None, "tool_calls": [{
        "id": "c1", "type": "function", "function": {"name": "search_kb", "arguments": json.dumps({"query": "x"})}}]}

    def model(request):
        body = json.loads(request.content)
        bodies.append(body)
        if not body.get("tools"):
            return httpx.Response(200, json=_completion({"role": "assistant", "content": "I could not find it."}))
        return httpx.Response(200, json=_completion(search))

    client = openai.OpenAI(base_url="http://model/v1", api_key="k",
                           http_client=httpx.Client(transport=httpx.MockTransport(model)))
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"passages": []})))
    text, messages = agent.run_turn([{"role": "user", "content": "x"}], "amira", client=client, http=http, max_steps=3)
    assert text == "I could not find it."
    assert len(bodies) == 4 and "tools" not in bodies[-1]
    assert bodies[-1]["messages"][-1]["content"] == agent.FINAL_NOTE
    assert messages[-1] == {"role": "assistant", "content": "I could not find it."}


def test_out_of_steps_and_final_call_refused_still_answers_plainly():
    """Live run 29 Nov: Groq answered 400 to the final call; the customer must still get a sentence."""
    search = {"role": "assistant", "content": None, "tool_calls": [{
        "id": "c1", "type": "function", "function": {"name": "search_kb", "arguments": "{}"}}]}

    def model(request):
        if not json.loads(request.content).get("tools"):
            return httpx.Response(400, json={"error": {"message": "tool_use_failed"}})
        return httpx.Response(200, json=_completion(search))

    client = openai.OpenAI(base_url="http://model/v1", api_key="k", max_retries=0,
                           http_client=httpx.Client(transport=httpx.MockTransport(model)))
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"passages": []})))
    text, _ = agent.run_turn([{"role": "user", "content": "x"}], "amira", client=client, http=http, max_steps=2)
    assert text == agent.OUT_OF_STEPS


def test_prompt_points_to_saved_beneficiaries_and_short_kb_searches():
    p = agent.SYSTEM_PROMPT
    assert "list_beneficiaries" in p and "nickname" in p and "never ask" in p.lower()
    assert "short" in p and "search_kb" in p
