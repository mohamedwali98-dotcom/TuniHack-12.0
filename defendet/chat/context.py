"""Chat-context helpers for the LLM plug (SPEC 7.1). Owner: Faouzi.

The client resends the whole conversation on every request, so stamping is deduplicated per lane
(`LaneManager.mark_seen`). Message `content` may be a string, a list of parts or None.
Stamps hold hashes only; nothing here keeps or logs raw outside text.
"""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

from defendet.config import Settings
from defendet.core.models import Origin, StampMatch, ToolMap
from defendet.core.stamps import make_stamp, match_text

log = logging.getLogger(__name__)

_OUTSIDE_ORIGINS = (Origin.OUTSIDE, Origin.DERIVED)
_HEADER_LINE = re.compile(r"^\s*(from|to|cc|subject|date|de|objet|à)\s*:", re.IGNORECASE)


class ContextReport(BaseModel):
    stamped: int = 0
    matches: list[StampMatch] = Field(default_factory=list)
    outside_seen: bool = False
    degraded: bool = False  # a stamping or matching step failed; the request still went on


def message_text(content: Any) -> str:
    """Plain text of an OpenAI message content: str as is, list of parts -> their text, else ''."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
        return " ".join(parts)
    return ""


def split_pasted(text: str, min_chars: int = 400) -> tuple[str, str]:
    """Split a user message into (owner's own sentences, pasted blocks).

    Pasted: paragraphs of at least `min_chars`, mail header lines (From:, Subject:, De :, ...)
    and `>` quoted lines. Only the first part may feed the mandate writer and the owner values.
    """
    owner: list[str] = []
    pasted: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text):
        if len(paragraph) >= min_chars:
            pasted.append(paragraph)
            continue
        para_owner: list[str] = []
        for line in paragraph.splitlines():
            if line.lstrip().startswith(">") or _HEADER_LINE.match(line):
                pasted.append(line)
            else:
                para_owner.append(line)
        if para_owner:
            owner.append("\n".join(para_owner))
    return "\n".join(owner).strip(), "\n".join(pasted).strip()


def _tool_names(messages: list[Any]) -> dict[str, str]:
    names: dict[str, str] = {}
    for m in messages:
        if isinstance(m, dict) and m.get("role") == "assistant" and isinstance(m.get("tool_calls"), list):
            for tc in m["tool_calls"]:
                if isinstance(tc, dict) and tc.get("id"):
                    fn = tc.get("function")
                    name = fn.get("name") if isinstance(fn, dict) else None
                    if isinstance(name, str):
                        names[str(tc["id"])] = name
    return names


def stamp_context(
    messages: list[Any],
    *,
    lane_id: str,
    lanes: Any,
    toolmap: ToolMap,
    settings: Settings,
    now: datetime,
    typed_fields: dict[str, dict[str, str]] | None = None,
) -> ContextReport:
    """Stamp every role=tool message once per lane, match every other message against the lane's stamps.

    `messages` are the ORIGINAL messages (the stamp hashes the original tool text, so matching works
    later); `typed_fields` (from the document rebuilder, keyed by tool_call_id) go into that tool's stamp.

    Never raises: a failing step sets `degraded` and the loop goes on with the next message.
    """
    report = ContextReport()
    names = _tool_names(messages)
    ttl = timedelta(hours=settings.stamp_ttl_hours)
    seen_matches: set[tuple[str, str]] = set()
    stamps = None  # loaded lazily, once; stamps added in this pass belong to tool messages only

    for m in messages:
        if not isinstance(m, dict):
            continue
        text = message_text(m.get("content"))
        if m.get("role") == "tool":
            name = names.get(str(m.get("tool_call_id") or "")) or m.get("name") or "unknown"
            try:
                origin = toolmap.spec_for(str(name), {}).result_origin
                if origin in _OUTSIDE_ORIGINS and text:
                    report.outside_seen = True
                if not text:
                    continue
                key = hashlib.sha256((str(m.get("tool_call_id") or "") + text).encode("utf-8")).hexdigest()
                if lanes.mark_seen(lane_id, key):
                    stamp = make_stamp(text, lane_id=lane_id, origin=origin, source=f"tool:{name}", ttl=ttl,
                                       typed_fields=(typed_fields or {}).get(str(m.get("tool_call_id") or "")), now=now)
                    lanes.add_stamp(lane_id, stamp)
                    report.stamped += 1
                    stamps = None
            except Exception as exc:  # noqa: BLE001 - degrade, never crash the customer's chat
                report.degraded = True
                log.warning("stamping a tool result failed: %s", type(exc).__name__)
            continue
        if not text:
            continue
        try:
            if stamps is None:
                stamps = lanes.stamps(lane_id, now)
            for match in match_text(text, stamps, jaccard=settings.minhash_jaccard, now=now):
                if (match.stamp_id, match.kind) not in seen_matches:
                    seen_matches.add((match.stamp_id, match.kind))
                    report.matches.append(match)
                if match.origin in _OUTSIDE_ORIGINS:
                    report.outside_seen = True
        except Exception as exc:  # noqa: BLE001
            report.degraded = True
            log.warning("matching a message failed: %s", type(exc).__name__)
    return report
