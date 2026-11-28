"""Process-wide shared state. Every plug runs in one process (shield/main.py) and shares this,
so the LLM plug and the tool plug see the same lanes, stamps and mandates."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from shield.config import Settings, load_explanations, load_settings, load_toolmap
from shield.core.lanes import LaneManager
from shield.core.models import ToolMap


@dataclass
class ShieldState:
    settings: Settings
    toolmap: ToolMap
    explanations: dict[str, dict[str, str]]
    lanes: LaneManager


@lru_cache(maxsize=1)
def get_state() -> ShieldState:
    settings = load_settings()
    return ShieldState(
        settings=settings,
        toolmap=load_toolmap(),
        explanations=load_explanations(),
        lanes=LaneManager(settings, store_dir=Path("data/lanes")),
    )
