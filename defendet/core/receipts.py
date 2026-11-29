"""Action hashes and receipts (SPEC §6.4). Owner: Hedi (action_hash is a shared contract)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Mapping

from defendet.core.models import Decision, Mandate, Receipt


def action_hash(tool: str, args: Mapping[str, Any]) -> str:
    """sha256 of canonical JSON of tool + args. A confirmation binds to this exact value.

    Shared contract: the LLM plug, the tool plug and the dashboard must all use this function.
    """
    canonical = json.dumps({"tool": tool, "args": args}, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def make_receipt(decision: Decision, mandate: Mandate | None, now: datetime | None = None) -> Receipt:
    """Receipt for an executed action; owner_quote comes from the mandate ("" when there is none)."""
    return Receipt(
        decision_id=decision.decision_id,
        action_hash=decision.action_hash,
        owner_quote=mandate.owner_quote if mandate else "",
        executed_at=now or datetime.now(timezone.utc),
        verdict=decision.verdict,
    )
