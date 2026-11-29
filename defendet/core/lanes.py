"""Lane manager (SPEC §6.6, §7.5): one lane per user. Owner: Faouzi.

lane_id_from_request is the shared contract for both plugs. LaneManager keeps lanes in memory with
a JSON snapshot per lane. One LaneManager instance lives in defendet/state.py and is shared by every
plug in the process.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from defendet.config import Settings, load_budgets, load_toolmap
from defendet.core.models import (
    Decision,
    Lane,
    LaneMode,
    Mandate,
    Stamp,
    ToolCall,
    ToolMap,
    Verdict,
)
from defendet.core.reason_codes import ReasonCode


def lane_id_from_request(body: Mapping[str, Any], headers: Mapping[str, str]) -> str:
    """OpenAI `user` field, then X-Defendet-User header, then a hash of the API key, then "anonymous".

    The API key never appears in the lane id, only the first 12 hex chars of its sha256.
    """
    lower = {k.lower(): v for k, v in headers.items()}
    if body.get("user"):
        return str(body["user"])
    if lower.get("x-defendet-user"):
        return lower["x-defendet-user"]
    auth = lower.get("authorization", "")
    if auth:
        key = auth.removeprefix("Bearer ").strip()
        return "key:" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    return "anonymous"


_RANK = {LaneMode.FULL: 0, LaneMode.HANDS_OFF: 1, LaneMode.READ_ONLY: 2}
_ZERO_USAGE = {"tokens_per_min": 0, "tool_calls_per_min": 0, "money_per_day": 0}


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


class LaneManager:
    """In-memory lanes with a JSON snapshot per lane in store_dir (SPEC §7.5).

    A broken lane store makes only that lane READ_ONLY; other lanes are never touched.
    """

    def __init__(self, settings: Settings, store_dir: Path | None = None, toolmap: ToolMap | None = None) -> None:
        self.settings = settings
        self.store_dir = store_dir
        self._toolmap = toolmap
        self._lanes: dict[str, Lane] = {}
        self._stamps: dict[str, list[Stamp]] = {}
        self._seen: dict[str, set[str]] = {}
        self._owner_words: dict[str, str] = {}  # memory only: never in the snapshot, events or logs
        self._windows: dict[str, dict[str, datetime]] = {}

    @property
    def toolmap(self) -> ToolMap:
        if self._toolmap is None:
            self._toolmap = load_toolmap()
        return self._toolmap

    # --- storage -------------------------------------------------------------------------

    def _path(self, lane_id: str) -> Path | None:
        if self.store_dir is None:
            return None
        return self.store_dir / (hashlib.sha256(lane_id.encode("utf-8")).hexdigest()[:16] + ".json")

    def _save(self, lane_id: str) -> None:
        path = self._path(lane_id)
        if path is None:
            return
        try:
            self.store_dir.mkdir(parents=True, exist_ok=True)
            data = {
                "lane": self._lanes[lane_id].model_dump(mode="json"),
                "stamps": [s.model_dump(mode="json") for s in self._stamps.get(lane_id, [])],
            }
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data), encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            # A store that cannot be written affects only this lane: it stops accepting actions.
            self._lanes[lane_id].mode = LaneMode.READ_ONLY

    def _load(self, lane_id: str) -> None:
        lane = Lane(lane_id=lane_id, budgets=load_budgets(lane_id), usage=dict(_ZERO_USAGE))
        stamps: list[Stamp] = []
        path = self._path(lane_id)
        if path is not None and path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                lane = Lane.model_validate(data["lane"])
                stamps = [Stamp.model_validate(s) for s in data.get("stamps", [])]
            except Exception:
                lane = Lane(
                    lane_id=lane_id,
                    budgets=load_budgets(lane_id),
                    usage=dict(_ZERO_USAGE),
                    mode=LaneMode.READ_ONLY,
                )
                stamps = []
        self._lanes[lane_id] = lane
        self._stamps[lane_id] = stamps

    def _roll(self, lane: Lane, key: str, unit: str, now: datetime) -> None:
        """Reset a windowed usage counter when its window (minute or day) has passed."""
        if unit == "minute":
            start = now.replace(second=0, microsecond=0)
        else:
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        win = self._windows.setdefault(lane.lane_id, {})
        if win.get(key) != start:
            if key in win:
                lane.usage[key] = 0
            win[key] = start

    # --- public API ----------------------------------------------------------------------

    def get(self, lane_id: str, now: datetime | None = None) -> Lane:
        """Return the lane, creating it on first use with config.load_budgets(lane_id).

        A lane with rule events returns to FULL after return_to_full_minutes without a new one.
        """
        now = _now(now)
        if lane_id not in self._lanes:
            self._load(lane_id)
        lane = self._lanes[lane_id]
        self._roll(lane, "tokens_per_min", "minute", now)
        self._roll(lane, "tool_calls_per_min", "minute", now)
        self._roll(lane, "money_per_day", "day", now)
        if lane.mode != LaneMode.FULL and lane.rule_events:
            quiet = timedelta(minutes=self.settings.lane.return_to_full_minutes)
            if now - max(lane.rule_events) > quiet:
                lane.mode = LaneMode.FULL
                lane.rule_events = []
                self._save(lane_id)
        return lane

    def stamps(self, lane_id: str, now: datetime | None = None) -> list[Stamp]:
        """This lane's stamps that have not expired."""
        now = _now(now)
        self.get(lane_id, now)
        return [s for s in self._stamps[lane_id] if s.expires_at > now]

    def add_stamp(self, lane_id: str, stamp: Stamp) -> None:
        self.get(lane_id, stamp.created_at)  # the stamp's own time, not the wall clock (keeps runs reproducible)
        self._stamps[lane_id].append(stamp)
        self._save(lane_id)

    def mark_seen(self, lane_id: str, key: str) -> bool:
        """True the first time a key is seen in this lane, False after (dedupes resent history)."""
        seen = self._seen.setdefault(lane_id, set())
        if key in seen:
            return False
        seen.add(key)
        return True

    def set_mandate(self, lane_id: str, mandate: Mandate | None, owner_value_hashes: Iterable[str]) -> None:
        """New owner message: replace the active mandate (when given), add to the owner value index."""
        lane = self.get(lane_id)
        if mandate is not None:
            lane.active_mandate = mandate
        for h in owner_value_hashes:
            if h not in lane.owner_value_hashes:
                lane.owner_value_hashes.append(h)
        self._save(lane_id)

    def set_owner_words(self, lane_id: str, text: str) -> None:
        """The customer's own sentences of the newest owner message (pasted blocks removed).

        Held in memory only for the agent engine: never written to the snapshot, an event or a log.
        Each new owner message replaces the previous words.
        """
        self._owner_words[lane_id] = text

    def owner_words(self, lane_id: str) -> str:
        """The owner's words of this lane's newest owner message, or "" when there are none."""
        return self._owner_words.get(lane_id, "")

    def record(self, lane_id: str, decision: Decision, call: ToolCall, now: datetime | None = None) -> Lane:
        """After every decision: count tool calls and money (ALLOW of moves_money), bump the mandate's
        calls_used, add a rule event on REFUSE, then apply the mode steps of SPEC §6.6."""
        now = _now(now)
        lane = self.get(lane_id, now)
        self._roll(lane, "tool_calls_per_min", "minute", now)
        self._roll(lane, "money_per_day", "day", now)
        lane.usage["tool_calls_per_min"] = lane.usage.get("tool_calls_per_min", 0) + 1
        effect = self.toolmap.spec_for(call.tool, call.args).effect

        if decision.verdict == Verdict.ALLOW:
            if effect == "moves_money":
                try:
                    lane.usage["money_per_day"] = lane.usage.get("money_per_day", 0) + float(call.args["amount"])
                except (KeyError, TypeError, ValueError):
                    pass
            if lane.active_mandate is not None:
                used = lane.active_mandate.calls_used
                used[call.tool] = used.get(call.tool, 0) + 1
        elif decision.verdict == Verdict.REFUSE:
            lane.rule_events.append(now)
            cfg = self.settings.lane
            window = timedelta(minutes=cfg.window_minutes)
            recent = sum(1 for t in lane.rule_events if now - t <= window)
            target = LaneMode.FULL
            if recent >= cfg.read_only_after_events:
                target = LaneMode.READ_ONLY
            elif recent >= cfg.hands_off_after_events:
                target = LaneMode.HANDS_OFF
            if ReasonCode.ARG_ORIGIN_OUTSIDE in decision.reason_codes and effect in ("moves_money", "sends_outside"):
                target = max(target, LaneMode.HANDS_OFF, key=_RANK.get)
            if _RANK[target] > _RANK[lane.mode]:  # never step down here
                lane.mode = target
        self._save(lane_id)
        return lane

    def charge_tokens(self, lane_id: str, tokens: int, now: datetime | None = None) -> bool:
        """Count tokens in the current minute; False when over tokens_per_min (LLM plug answers 429)."""
        now = _now(now)
        lane = self.get(lane_id, now)
        self._roll(lane, "tokens_per_min", "minute", now)
        used = lane.usage.get("tokens_per_min", 0)
        if used + tokens > lane.budgets.get("tokens_per_min", float("inf")):
            return False
        lane.usage["tokens_per_min"] = used + tokens
        self._save(lane_id)
        return True

    def owner_confirmed(self, lane_id: str, now: datetime | None = None) -> Lane:
        """An owner confirmation in this lane returns it to full mode."""
        lane = self.get(lane_id, now)
        lane.mode = LaneMode.FULL
        lane.rule_events = []
        self._save(lane_id)
        return lane
