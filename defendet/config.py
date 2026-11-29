"""Loads config/*.yaml and environment variables. Shared by every plug."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel

from defendet.core.models import ToolMap

CONFIG_DIR = Path(os.environ.get("DEFENDET_CONFIG_DIR", Path(__file__).resolve().parent.parent / "config"))


class LaneSettings(BaseModel):
    hands_off_after_events: int = 2
    read_only_after_events: int = 5
    window_minutes: int = 10
    return_to_full_minutes: int = 30


class Settings(BaseModel):
    fail_mode: Literal["closed", "open_reads"] = "closed"
    enforcement: Literal["tool_plug", "llm_rewrite"] = "tool_plug"
    minhash_jaccard: float = 0.6
    stamp_ttl_hours: int = 72
    memory_stamp_ttl_days: int = 30
    pasted_block_min_chars: int = 400
    lane: LaneSettings = LaneSettings()
    upstream_llm_url: str = "http://localhost:11434/v1"
    upstream_api_key: str = "ollama"
    tools_upstream: str = "http://localhost:9000"
    helper_llm_url: str = "http://localhost:11434/v1"
    helper_model: str = "qwen2.5:7b-instruct"
    hf_upstream: str = "https://huggingface.co"
    dashboard_url: str = "http://localhost:8400"


_ENV = {
    "DEFENDET_FAIL_MODE": "fail_mode",
    "DEFENDET_ENFORCEMENT": "enforcement",
    "DEFENDET_UPSTREAM_LLM_URL": "upstream_llm_url",
    "DEFENDET_UPSTREAM_API_KEY": "upstream_api_key",
    "DEFENDET_TOOLS_UPSTREAM": "tools_upstream",
    "HELPER_LLM_URL": "helper_llm_url",
    "HELPER_MODEL": "helper_model",
    "HF_UPSTREAM": "hf_upstream",
    "DEFENDET_DASHBOARD_URL": "dashboard_url",
}


def _read(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_toolmap(path: Path | None = None) -> ToolMap:
    return ToolMap.model_validate(_read(path or CONFIG_DIR / "toolmap.yaml"))


def load_budgets(lane_id: str | None = None, path: Path | None = None) -> dict[str, float]:
    """Default budgets, with the lane's overrides applied when lane_id is given."""
    data = _read(path or CONFIG_DIR / "budgets.yaml")
    budgets = {k: float(v) for k, v in (data.get("default") or {}).items()}
    if lane_id:
        budgets.update({k: float(v) for k, v in ((data.get("lanes") or {}).get(lane_id) or {}).items()})
    return budgets


def load_explanations(path: Path | None = None) -> dict[str, dict[str, str]]:
    """Reason code -> language -> sentence template."""
    return _read(path or CONFIG_DIR / "explanations.yaml")


def load_settings(path: Path | None = None) -> Settings:
    data = _read(path or CONFIG_DIR / "defendet.yaml")
    for env, field in _ENV.items():
        if os.environ.get(env):
            data[field] = os.environ[env]
    return Settings.model_validate(data)
