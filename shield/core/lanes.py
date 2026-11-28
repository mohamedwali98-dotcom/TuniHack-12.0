"""Lane manager (SPEC §6.6, §7.5): one lane per user. Owner: Faouzi.

lane_id_from_request is implemented (shared contract for both plugs); LaneManager is a stub.
One LaneManager instance lives in shield/state.py and is shared by every plug in the process.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping

from shield.config import Settings
from shield.core.models import Decision, Lane, Mandate, Stamp, ToolCall


def lane_id_from_request(body: Mapping[str, Any], headers: Mapping[str, str]) -> str:
    """OpenAI `user` field, then X-Shield-User header, then a hash of the API key, then "anonymous".

    The API key never appears in the lane id, only the first 12 hex chars of its sha256.
    """
    lower = {k.lower(): v for k, v in headers.items()}
    if body.get("user"):
        return str(body["user"])
    if lower.get("x-shield-user"):
        return lower["x-shield-user"]
    auth = lower.get("authorization", "")
    if auth:
        key = auth.removeprefix("Bearer ").strip()
        return "key:" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    return "anonymous"


class LaneManager:
    """In-memory lanes with a JSON snapshot per lane in store_dir (SPEC §7.5).

    A broken lane store makes only that lane READ_ONLY; other lanes are never touched.
    """

    def __init__(self, settings: Settings, store_dir: Path | None = None) -> None:
        self.settings = settings
        self.store_dir = store_dir
        self._lanes: dict[str, Lane] = {}
        self._stamps: dict[str, list[Stamp]] = {}

    def get(self, lane_id: str) -> Lane:
        """Return the lane, creating it on first use with config.load_budgets(lane_id)."""
        raise NotImplementedError("Faouzi")

    def stamps(self, lane_id: str, now: datetime | None = None) -> list[Stamp]:
        """This lane's stamps that have not expired."""
        raise NotImplementedError("Faouzi")

    def add_stamp(self, lane_id: str, stamp: Stamp) -> None:
        raise NotImplementedError("Faouzi")

    def set_mandate(self, lane_id: str, mandate: Mandate, owner_value_hashes: Iterable[str]) -> None:
        """New owner message: replace the active mandate and the owner value index."""
        raise NotImplementedError("Faouzi")

    def record(self, lane_id: str, decision: Decision, call: ToolCall, now: datetime | None = None) -> Lane:
        """After every decision: count tool calls and money (ALLOW of moves_money), bump the mandate's
        calls_used, add a rule event on REFUSE, then apply the mode steps of SPEC §6.6."""
        raise NotImplementedError("Faouzi")

    def charge_tokens(self, lane_id: str, tokens: int, now: datetime | None = None) -> bool:
        """Count tokens in the current minute; False when over tokens_per_min (LLM plug answers 429)."""
        raise NotImplementedError("Faouzi")

    def owner_confirmed(self, lane_id: str, now: datetime | None = None) -> Lane:
        """An owner confirmation in this lane returns it to full mode."""
        raise NotImplementedError("Faouzi")
