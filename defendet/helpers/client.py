"""One OpenAI-compatible client for every AI helper (SPEC 7.7). Owner: Faouzi.

temperature=0, JSON output, every call logged with its latency.
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

import httpx
import openai

from defendet.config import Settings

log = logging.getLogger("defendet.helpers")


class HelperClient:
    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self._client = openai.AsyncOpenAI(
            base_url=settings.helper_llm_url,
            api_key=os.environ.get("HELPER_API_KEY") or "ollama",  # hosted helper (e.g. Groq); Ollama ignores it
            timeout=10,
            http_client=http_client,
        )

    async def json_call(self, system: str, user: str, schema: dict[str, Any] | None = None) -> dict[str, Any]:
        """Call HELPER_MODEL at HELPER_LLM_URL and return the parsed JSON object.
        Raises on timeout or invalid JSON; callers fall back (SPEC 7.9)."""
        start = time.perf_counter()
        ok = False
        try:
            resp = await self._client.chat.completions.create(
                model=self.settings.helper_model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                temperature=0,
                response_format={"type": "json_object"},
            )
            content = resp.choices[0].message.content
            try:
                data = json.loads(content or "")
            except (TypeError, ValueError) as exc:
                raise ValueError("helper reply is not valid JSON") from exc
            if not isinstance(data, dict):
                raise ValueError("helper reply is not a JSON object")
            ok = True
            return data
        finally:
            log.info("helper call model=%s latency_ms=%d ok=%s", self.settings.helper_model,
                     int((time.perf_counter() - start) * 1000), ok)
