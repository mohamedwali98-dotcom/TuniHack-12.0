"""Mandate helpers (SPEC §6.2, I1). Owner: Hedi.

The mandate itself is written by the mandate writer helper (shield/helpers/mandate_writer.py,
Faouzi). This module holds the deterministic parts the decision core and plugs need.
"""

from __future__ import annotations

from datetime import datetime

from shield.core.models import Language, Mandate


def owner_text_hash(owner_text: str) -> str:
    """sha256 hex of the owner's sentence(s), for Mandate.owner_text_hash."""
    raise NotImplementedError("Hedi")


def fallback_mandate(*, lane_id: str, owner_text: str, language: Language = "mixed", now: datetime | None = None) -> Mandate:
    """Helper LLM down (SPEC §7.9): no grants, degraded=True, owner_quote = first 200 chars.
    decide() then answers ASK [SHIELD_DEGRADED] for consequential tools; reads still pass."""
    raise NotImplementedError("Hedi")


def is_expired(mandate: Mandate, turns_since_created: int) -> bool:
    """True once turns_since_created >= mandate.expires_after_turns."""
    raise NotImplementedError("Hedi")
