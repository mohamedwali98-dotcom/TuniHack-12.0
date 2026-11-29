"""Live dashboard (SPEC 7.8), port 8400. Owner: Faouzi.

Contract: plugs POST ShieldEvent JSON to /events (see shield/events.py); the page reads an SSE stream.
"""

from __future__ import annotations

import asyncio
import os
from collections import deque
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from sse_starlette.sse import EventSourceResponse

from shield.core.models import ShieldEvent

STATIC_DIR = Path(__file__).parent / "static"
KEEP_EVENTS = 500


class EventHub:
    """Keeps the last events in memory and fans each new one out to subscriber queues."""

    def __init__(self, keep: int = KEEP_EVENTS) -> None:
        self._events: deque[ShieldEvent] = deque(maxlen=keep)
        self._subscribers: set[asyncio.Queue] = set()

    def publish(self, event: ShieldEvent) -> None:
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

app = FastAPI(title="shield dashboard")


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
    host = os.environ.get("SHIELD_PLUG_HOST", "127.0.0.1")
    async with httpx.AsyncClient(timeout=0.5) as client:
        up = await asyncio.gather(*(_probe(client, host, p) for p in PLUG_PORTS.values()))
    return {name: {"port": port, "reachable": ok} for (name, port), ok in zip(PLUG_PORTS.items(), up)}


@app.post("/events", status_code=202)
def post_event(event: ShieldEvent) -> dict:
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
