"""Mandate writer (SPEC 7.7, I1). Owner: Faouzi.

Input: only the owner's own sentences (pasted blocks removed) + tool and argument names.
It never sees documents or tool results. Handles Derja (Arabizi and Arabic script), French, English.
"""

from __future__ import annotations

from shield.core.models import Mandate, ToolMap
from shield.helpers.client import HelperClient


async def write_mandate(owner_text: str, *, lane_id: str, toolmap: ToolMap, client: HelperClient) -> Mandate:
    """Owner words -> Mandate. "pay this invoice" / "khalles el facture hedhi" -> delegated
    ["to_iban", "amount"]. On any helper failure returns core.mandate.fallback_mandate(...)."""
    raise NotImplementedError("Faouzi")
