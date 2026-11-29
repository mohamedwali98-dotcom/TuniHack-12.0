"""Process-wide shared state. Every plug runs in one process (defendet/main.py) and shares this,
so the LLM plug and the tool plug see the same lanes, stamps and mandates."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from defendet.config import Settings, load_explanations, load_settings, load_toolmap
from defendet.core.lanes import LaneManager
from defendet.core.models import ToolMap


@dataclass
class DefendetState:
    settings: Settings
    toolmap: ToolMap
    explanations: dict[str, dict[str, str]]
    lanes: LaneManager


@lru_cache(maxsize=1)
def get_state() -> DefendetState:
    settings = load_settings()
    return DefendetState(
        settings=settings,
        toolmap=load_toolmap(),
        explanations=load_explanations(),
        lanes=LaneManager(settings, store_dir=Path("data/lanes")),
    )
