"""Mandate helpers (SPEC §6.2, I1). Owner: Hedi.

The mandate itself is written by the mandate writer helper (defendet/helpers/mandate_writer.py,
Faouzi). This module holds the deterministic parts the decision core and plugs need.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone

from defendet.core.models import Language, Mandate


def owner_text_hash(owner_text: str) -> str:
    """sha256 hex of the owner's sentence(s), for Mandate.owner_text_hash."""
    return hashlib.sha256(owner_text.encode("utf-8")).hexdigest()


def fallback_mandate(*, lane_id: str, owner_text: str, language: Language = "mixed", now: datetime | None = None) -> Mandate:
    """Helper LLM down (SPEC §7.9): no grants, degraded=True, owner_quote = first 200 chars.
    decide() then answers ASK [DEFENDET_DEGRADED] for consequential tools; reads still pass."""
    return Mandate(
        mandate_id=uuid.uuid4().hex,
        lane_id=lane_id,
        owner_text_hash=owner_text_hash(owner_text),
        owner_quote=owner_text[:200],
        language=language,
        grants=[],
        created_at=now or datetime.now(timezone.utc),
        degraded=True,
    )


def is_expired(mandate: Mandate, turns_since_created: int) -> bool:
    """True once turns_since_created >= mandate.expires_after_turns."""
    return turns_since_created >= mandate.expires_after_turns
