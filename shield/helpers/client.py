"""One OpenAI-compatible client for every AI helper (SPEC 7.7). Owner: Faouzi.

temperature=0, JSON output, every call logged with its latency.
"""

from __future__ import annotations

from typing import Any

from shield.config import Settings


class HelperClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def json_call(self, system: str, user: str, schema: dict[str, Any] | None = None) -> dict[str, Any]:
        """Call HELPER_MODEL at HELPER_LLM_URL and return the parsed JSON object.
        Raises on timeout or invalid JSON; callers fall back (SPEC 7.9)."""
        raise NotImplementedError("Faouzi")
