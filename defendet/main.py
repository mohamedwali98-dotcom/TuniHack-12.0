"""Run every plug in one process so they share defendet.state (lanes, stamps, mandates).

    uv run python -m defendet.main

Ports: LLM plug 8100, tool plug 8200, model plug 8300, dashboard 8400. Owner: Wali.
"""

from __future__ import annotations

import asyncio
import os

import uvicorn

from defendet.dashboard.app import app as dashboard_app
from defendet.plugs.llm_plug import app as llm_app
from defendet.plugs.model_plug import app as model_app
from defendet.plugs.tool_plug import app as tool_app

APPS = [(llm_app, 8100), (tool_app, 8200), (model_app, 8300), (dashboard_app, 8400)]


async def serve(host: str = os.environ.get("DEFENDET_HOST", "0.0.0.0")) -> None:
    servers = [uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="info")) for app, port in APPS]
    await asyncio.gather(*(s.serve() for s in servers))


if __name__ == "__main__":
    asyncio.run(serve())
