import asyncio
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from shield.core.models import ShieldEvent
from shield.dashboard.app import EventHub, app


def ev(lane: str | None, kind: str = "decision", **payload) -> ShieldEvent:
    return ShieldEvent(kind=kind, lane_id=lane, at=datetime.now(timezone.utc), payload=payload)


def test_publish_then_recent():
    hub = EventHub()
    for i in range(3):
        hub.publish(ev("amira", n=i))
    out = hub.recent()
    assert [e["payload"]["n"] for e in out] == [0, 1, 2]  # newest last
    assert [e["payload"]["n"] for e in hub.recent(limit=2)] == [1, 2]


def test_keeps_only_last_500():
    hub = EventHub()
    for i in range(520):
        hub.publish(ev("amira", n=i))
    out = hub.recent(limit=1000)
    assert len(out) == 500 and out[0]["payload"]["n"] == 20


def test_recent_filters_by_lane():
    hub = EventHub()
    hub.publish(ev("amira", n=1))
    hub.publish(ev("youssef", n=2))
    hub.publish(ev(None, n=3))
    assert [e["payload"]["n"] for e in hub.recent(lane_id="youssef")] == [2]


def test_post_events_validates():
    c = TestClient(app)
    assert c.post("/events", json={"kind": "nonsense"}).status_code == 422
    good = {"kind": "lane", "lane_id": "amira", "at": "2026-11-28T10:00:00Z", "payload": {"mode": "full"}}
    r = c.post("/events", json=good)
    assert r.status_code == 202 and r.json() == {"ok": True}
    assert any(e["lane_id"] == "amira" for e in c.get("/events/recent").json())


async def test_subscriber_receives_event():
    hub = EventHub()
    q = hub.subscribe()
    hub.publish(ev("amira", n=7))
    got = await asyncio.wait_for(q.get(), timeout=1)
    assert got.payload["n"] == 7
    hub.unsubscribe(q)
    hub.publish(ev("amira", n=8))
    assert q.empty()


def test_index_served():
    r = TestClient(app).get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "EventSource" in r.text
    assert TestClient(app).get("/healthz").json() == {"ok": True, "plug": "dashboard"}


def test_plugs_reports_reachability(monkeypatch):
    import shield.dashboard.app as dash

    real_client = httpx.AsyncClient

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.port == 8100:
            return httpx.Response(200, json={"ok": True, "plug": "llm"})
        raise httpx.ConnectError("down")

    monkeypatch.setattr(dash.httpx, "AsyncClient", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    assert TestClient(app).get("/plugs").json() == {
        "rag": {"port": 8100, "reachable": True},
        "agent": {"port": 8200, "reachable": False},
        "mlops": {"port": 8300, "reachable": False},
    }
