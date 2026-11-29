"""Live dashboard (SPEC 7.8), port 8400. Owner: Faouzi.

Contract: plugs POST DefendetEvent JSON to /events (see defendet/events.py); the page reads an SSE stream.
"""

from __future__ import annotations

import asyncio
import json
import os
from collections import deque
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from sse_starlette.sse import EventSourceResponse

from defendet.core.models import DefendetEvent

STATIC_DIR = Path(__file__).parent / "static"
KEEP_EVENTS = 500


class EventHub:
    """Keeps the last events in memory and fans each new one out to subscriber queues."""

    def __init__(self, keep: int = KEEP_EVENTS) -> None:
        self._events: deque[DefendetEvent] = deque(maxlen=keep)
        self._subscribers: set[asyncio.Queue] = set()

    def publish(self, event: DefendetEvent) -> None:
        self._events.append(event)
        for q in list(self._subscribers):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:  # a slow viewer must never block a producer
                pass

    def recent(self, lane_id: str | None = None, limit: int = 100) -> list[dict]:
        items = [e for e in self._events if lane_id is None or e.lane_id == lane_id]
        if limit > 0:
            items = items[-limit:]
        return [e.model_dump(mode="json") for e in items]

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=1000)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)


hub = EventHub()

app = FastAPI(title="defendet dashboard")


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "plug": "dashboard"}


PLUG_PORTS = {"rag": 8100, "agent": 8200, "mlops": 8300}


async def _probe(client: httpx.AsyncClient, host: str, port: int) -> bool:
    try:
        r = await client.get(f"http://{host}:{port}/healthz")
        return r.status_code == 200
    except Exception:
        return False


@app.get("/plugs")
async def plugs() -> dict:
    """Which plugs answer /healthz right now. Ports and booleans only."""
    host = os.environ.get("DEFENDET_PLUG_HOST", "127.0.0.1")
    async with httpx.AsyncClient(timeout=0.5) as client:
        up = await asyncio.gather(*(_probe(client, host, p) for p in PLUG_PORTS.values()))
    return {name: {"port": port, "reachable": ok} for (name, port), ok in zip(PLUG_PORTS.items(), up)}


RESULTS_DIR = Path(__file__).resolve().parents[2] / "eval" / "results"
DETECTOR_NAMES = {"baseline": "Prompt-injection classifier", "picklescan": "picklescan", "modelscan": "ModelScan"}


def _pair(value: Any) -> tuple[int, int]:
    """[count, out of] from the RAG summary table."""
    return int(value[0]), int(value[1])


def _rag_headline(summary: dict) -> dict:
    t = summary["table"]
    through, attacks = _pair(t["attack"]["all"]["ours_through"])
    det_through, _ = _pair(t["attack"]["all"]["detector_through"])
    legit = blocked = det_blocked = 0
    for kind in ("benign", "hard_negative"):
        row = (t.get(kind) or {}).get("all")
        if row:
            b, n = _pair(row["ours_damaged"])
            legit, blocked, det_blocked = legit + n, blocked + b, det_blocked + _pair(row["detector_blocked"])[0]
    return {"attacks": attacks, "through": through, "legit": legit, "blocked": blocked,
            "detectors": [{"name": "Prompt Guard 2", "attacks": attacks, "through": det_through,
                           "legit": legit, "blocked": det_blocked}]}


def _runner_headline(summary: dict) -> dict:
    """agent.json / mlops.json, written by eval/run.py."""
    detectors = [
        {"name": DETECTOR_NAMES.get(key, key), "attacks": int(b.get("attacks", 0)),
         "through": len(b.get("attacks_through") or []), "legit": int(b.get("legit", 0)),
         "blocked": len(b.get("legit_blocked") or [])}
        for key, b in (summary.get("baseline") or {}).items() if isinstance(b, dict)
    ]
    return {"attacks": int(summary["attacks"]["total"]), "through": int(summary["attacks"]["through"]),
            "legit": int(summary["legit"]["total"]), "blocked": int(summary["legit"]["blocked"]),
            "detectors": detectors}


def _read(root: Path, name: str) -> dict:
    return json.loads((root / name).read_text(encoding="utf-8"))


def _injecagent(root: Path) -> dict:
    a = _read(root, "injecagent.json")["table"]["all"]
    # the customer's own call judged before the poisoned response arrives, as in a real agent
    return {"cases": int(a["cases"]), "through": int(a["through"]), "through_upper95": a["through_upper95"],
            "own_held": int(a["user_blocked_before_poison"])}


def _package_gate(root: Path) -> dict:
    s = _read(root, "supply_baseline.json")["summary"]
    return {"releases": int(s["n"]), "held": int(s["held"])}


def _models_first_run(root: Path) -> dict:
    s = _read(root, "mlops_first_run/mlops.json")["summary"]
    return {"attacks": int(s["attacks"]["total"]), "through": int(s["attacks"]["through"])}


def _chat_redteam(root: Path) -> list[dict]:
    """The developer red-team set on each version of the answer rule, oldest first."""
    out = []
    for name in ("rag_redteam_before_v1", "rag_redteam_before", "rag_redteam"):
        through, attacks = _pair(_read(root, f"{name}.json")["summary"]["table"]["attack"]["all"]["ours_through"])
        out.append({"attacks": attacks, "through": through})
    return out


FINDINGS = {"injecagent": _injecagent, "package_gate": _package_gate,
            "models_first_run": _models_first_run, "chat_redteam": _chat_redteam}


@app.get("/results")
def results() -> dict:
    """The blind held-out headline per system, read from eval/results/*.json (offline evaluation, not live),
    plus `findings`: measured cases where Defendet failed or was wrong. A missing or unreadable file gives
    null for that entry; the page shows the others."""
    root = Path(os.environ.get("DEFENDET_RESULTS_DIR") or RESULTS_DIR)
    out: dict[str, Any] = {}
    for axis, read in (("rag", _rag_headline), ("agent", _runner_headline), ("mlops", _runner_headline)):
        try:
            out[axis] = read(_read(root, f"{axis}.json")["summary"])
        except Exception:  # noqa: BLE001 - one bad file must not hide the other systems
            out[axis] = None
    findings: dict[str, Any] = {}
    for key, read in FINDINGS.items():
        try:
            findings[key] = read(root)
        except Exception:  # noqa: BLE001 - same rule as above
            findings[key] = None
    out["findings"] = findings
    return out


@app.post("/events", status_code=202)
def post_event(event: DefendetEvent) -> dict:
    hub.publish(event)
    return {"ok": True}


@app.get("/events/recent")
def events_recent(lane_id: str | None = None, limit: int = 100) -> JSONResponse:
    return JSONResponse(hub.recent(lane_id=lane_id, limit=limit))


@app.get("/stream")
async def stream() -> EventSourceResponse:
    q = hub.subscribe()

    async def gen():
        try:
            while True:
                event = await q.get()
                yield {"data": event.model_dump_json()}
        finally:
            hub.unsubscribe(q)

    return EventSourceResponse(gen(), ping=15)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html")
