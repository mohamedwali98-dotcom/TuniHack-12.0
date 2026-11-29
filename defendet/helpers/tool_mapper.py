"""Tool mapper (SPEC 7.7, I8-light). Owner: Faouzi. First thing to cut if time runs short.

Runs once at setup on the app's tool list; drafts config/toolmap.yaml for the admin to review.
Runtime checks never call it.
"""

from __future__ import annotations

from typing import Any

from defendet.core.models import ToolMap
from defendet.helpers.client import HelperClient


async def draft_toolmap(tools: list[dict[str, Any]], *, client: HelperClient) -> ToolMap:
    """OpenAI tools JSON (or MCP tool list) -> draft ToolMap."""
    raise NotImplementedError("Faouzi")
