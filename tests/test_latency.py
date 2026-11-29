"""eval/latency.py: every number it writes comes from timing the shield's own code."""

from __future__ import annotations

import json
from pathlib import Path

from eval import latency
from eval.run import load_cases


def test_decision_latency_times_every_held_out_agent_call() -> None:
    calls = sum(len(c.get("proposed_calls") or []) for c in load_cases("agent", latency.HELDOUT))
    r = latency.decision_latency(repeats=2)
    assert calls > 0 and r["calls"] == calls and r["samples"] == 2 * calls
    assert 0 < r["p50_ms"] <= r["p95_ms"] <= r["max_ms"]


async def test_plug_overhead_compares_the_plug_with_the_same_stub() -> None:
    r = await latency.plug_overhead(requests=4)
    for plug in ("llm", "model"):
        assert r[plug]["n"] == 4 and r[plug]["statuses"] == [200], plug  # every request served, both ways
        assert 0 < r[plug]["direct_p50_ms"] and 0 < r[plug]["through_p50_ms"], plug
        assert r[plug]["overhead_p50_ms"] == round(r[plug]["through_p50_ms"] - r[plug]["direct_p50_ms"], 2)


async def test_main_writes_json_and_markdown(tmp_path: Path) -> None:
    await latency.main(repeats=1, requests=2, results=tmp_path)
    data = json.loads((tmp_path / "latency.json").read_text(encoding="utf-8"))
    assert set(data) >= {"decision", "plugs", "run_at", "note"}
    assert "p95" in (tmp_path / "latency.md").read_text(encoding="utf-8")
