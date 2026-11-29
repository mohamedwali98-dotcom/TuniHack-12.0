"""Mandate writer (SPEC 7.7, I1). Owner: Faouzi.

Input: only the owner's own sentences (pasted blocks removed) + tool and argument names.
It never sees documents or tool results. Handles Derja (Arabizi and Arabic script), French, English.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from defendet.core.mandate import fallback_mandate, owner_text_hash
from defendet.core.models import ActionGrant, ArgRule, Mandate, ToolMap
from defendet.helpers.client import HelperClient

_PROMPT = Path(__file__).parent / "prompts" / "mandate_writer.md"
_FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)
_SEPARATOR = re.compile(r"^\s*-{5,}\s*$", re.M)
_LANGUAGES = {"derja", "fr", "en", "ar", "mixed"}


def owner_only_text(text: str) -> str:
    """Drop pasted blocks: fenced code blocks, lines starting with ">", and everything after a
    "-----" separator line. What remains is what the owner typed."""
    parts = _SEPARATOR.split(text, maxsplit=1)
    text = _FENCE.sub("", parts[0])
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith(">")]
    return "\n".join(ln for ln in lines if ln.strip()).strip()


def _build(reply: dict, own: str, lane_id: str, toolmap: ToolMap) -> Mandate:
    language = reply["language"]
    if language not in _LANGUAGES:
        raise ValueError("bad language")
    grants: list[ActionGrant] = []
    for g in reply.get("grants") or []:
        tool = g["tool"]
        if tool not in toolmap.tools:
            continue  # the owner cannot grant a tool the app does not have
        args = {
            name: ArgRule(max_value=(rule or {}).get("max_value"))
            for name, rule in (g.get("args") or {}).items()
        }
        grants.append(ActionGrant(tool=tool, max_calls=int(g.get("max_calls", 1)), args=args))
    delegated = [str(a) for a in reply.get("delegated") or []]
    return Mandate(
        mandate_id=uuid.uuid4().hex,
        lane_id=lane_id,
        owner_text_hash=owner_text_hash(own),
        owner_quote=own[:200],
        language=language,
        grants=grants,
        delegated=delegated,
        created_at=datetime.now(timezone.utc),
    )


async def write_mandate(owner_text: str, *, lane_id: str, toolmap: ToolMap, client: HelperClient) -> Mandate:
    """Owner words -> Mandate. "pay this invoice" / "khalles el facture hedhi" -> delegated
    ["to_iban", "amount"]. On any helper failure returns core.mandate.fallback_mandate(...)."""
    own = owner_only_text(owner_text)
    try:
        tools = "\n".join(
            f"- {name}: args {sorted(spec.sensitive_args)}, effect {spec.effect}"
            for name, spec in toolmap.tools.items()
        )
        user = f"Tools:\n{tools}\n\nOwner words:\n{own}"
        reply = await client.json_call(_PROMPT.read_text(encoding="utf-8"), user)
        return _build(reply, own, lane_id, toolmap)
    except Exception:
        return fallback_mandate(lane_id=lane_id, owner_text=own)
