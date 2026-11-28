"""Live dashboard (SPEC 7.8), port 8400. Owner: Faouzi.

Contract: plugs POST ShieldEvent JSON to /events (see shield/events.py); the page reads an SSE stream.
"""

from fastapi import FastAPI

app = FastAPI(title="shield dashboard")


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "plug": "dashboard"}
