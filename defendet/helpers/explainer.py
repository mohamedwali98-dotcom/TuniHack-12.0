"""Explainer (SPEC 7.7). Owner: Faouzi.

Runs after decide(): reason codes + value origins -> one plain sentence in the user's language.
decide() already fills a template sentence; this only improves it. Never on the decision path.
"""

from __future__ import annotations

from defendet.core.models import Decision, Language
from defendet.helpers.client import HelperClient


async def explain(decision: Decision, language: Language, *, client: HelperClient) -> str:
    """One sentence that names the missing authority, never accuses a person or document.
    On helper failure return decision.explanation unchanged."""
    raise NotImplementedError("Faouzi")
