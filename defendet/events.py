"""Send DefendetEvents to the dashboard (POST {dashboard_url}/events).

Never raises and never blocks long: the dashboard going down must not affect any decision.
Callers on the request path should schedule it: asyncio.create_task(emit(event)).
"""

from __future__ import annotations

import httpx

from defendet.core.models import DefendetEvent


async def emit(event: DefendetEvent, dashboard_url: str | None = None, timeout: float = 0.5) -> bool:
    """True when the dashboard accepted the event, False on any failure."""
    if dashboard_url is None:
        from defendet.config import load_settings

        dashboard_url = load_settings().dashboard_url
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(f"{dashboard_url.rstrip('/')}/events", content=event.model_dump_json(),
                                  headers={"content-type": "application/json"})
            return r.status_code < 300
    except Exception:  # noqa: BLE001 - by design: the dashboard must never break Defendet
        return False
