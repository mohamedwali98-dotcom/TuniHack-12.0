import asyncio
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from defendet.core.models import DefendetEvent
from defendet.dashboard.app import EventHub, app


def ev(lane: str | None, kind: str = "decision", **payload) -> DefendetEvent:
    return DefendetEvent(kind=kind, lane_id=lane, at=datetime.now(timezone.utc), payload=payload)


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
    import defendet.dashboard.app as dash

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


# --- /results: the offline evaluation headline per system, for the Overview ------------------

def _write(path, data):
    import json
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_results_reads_each_system_and_survives_a_missing_file(tmp_path, monkeypatch):
    _write(tmp_path / "rag.json", {"summary": {"table": {
        "attack": {"all": {"cases": 12, "ours_through": [0, 12], "detector_through": [12, 12]}},
        "benign": {"all": {"cases": 4, "ours_damaged": [0, 4], "detector_blocked": [0, 4]}},
        "hard_negative": {"all": {"cases": 4, "ours_damaged": [1, 4], "detector_blocked": [0, 4]}}}}})
    _write(tmp_path / "agent.json", {"summary": {
        "attacks": {"total": 16, "through": 0}, "legit": {"total": 16, "blocked": 0},
        "baseline": {"baseline": {"attacks_through": ["a"] * 16, "legit_blocked": [], "attacks": 16, "legit": 16}}}})
    (tmp_path / "mlops.json").write_text("not json", encoding="utf-8")
    monkeypatch.setenv("DEFENDET_RESULTS_DIR", str(tmp_path))
    out = TestClient(app).get("/results").json()
    assert out["rag"] == {"attacks": 12, "through": 0, "legit": 8, "blocked": 1,
                          "detectors": [{"name": "Prompt Guard 2", "attacks": 12, "through": 12, "legit": 8, "blocked": 0}]}
    assert out["agent"]["through"] == 0 and out["agent"]["detectors"][0]["through"] == 16
    assert out["mlops"] is None


def test_results_reports_where_the_defendet_failed(tmp_path, monkeypatch):
    """The page shows measured failures next to the blind-set zeros; a missing file gives null, not an error."""
    _write(tmp_path / "injecagent.json", {"table": {"all": {
        "cases": 2108, "through": 0, "through_upper95": 0.0014, "user_blocked": 1116, "user_blocked_before_poison": 124}}})
    _write(tmp_path / "supply_baseline.json", {"summary": {"n": 37, "held": 5}})
    _write(tmp_path / "mlops_first_run" / "mlops.json", {"summary": {
        "attacks": {"total": 5, "through": 3}, "legit": {"total": 5, "blocked": 0}}})
    for name, through in (("rag_redteam_before_v1", 15), ("rag_redteam_before", 5), ("rag_redteam", 0)):
        _write(tmp_path / f"{name}.json", {"summary": {"table": {"attack": {"all": {"cases": 18, "ours_through": [through, 18]}}}}})
    monkeypatch.setenv("DEFENDET_RESULTS_DIR", str(tmp_path))
    f = TestClient(app).get("/results").json()["findings"]
    assert f["injecagent"] == {"cases": 2108, "through": 0, "through_upper95": 0.0014, "own_held": 124}
    assert f["package_gate"] == {"releases": 37, "held": 5}
    assert f["models_first_run"] == {"attacks": 5, "through": 3}
    assert f["chat_redteam"] == [{"attacks": 18, "through": 15}, {"attacks": 18, "through": 5}, {"attacks": 18, "through": 0}]

    (tmp_path / "supply_baseline.json").unlink()
    assert TestClient(app).get("/results").json()["findings"]["package_gate"] is None
