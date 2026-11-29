"""Latency (SPEC 10): what Defendet adds per decision and per request. Owner: Wali.

1. Decision: `check_call` (the tool plug's per-call check, `decide()` inside) on every proposed call in
   eval/heldout/agent. Mandate from `expected_grants` (oracle, as AGENT_EVAL_MANDATE=oracle), outside items
   stamped without typed fields: no model call is timed. Each call runs `repeats` times on a fresh lane
   memory, so every run takes the same path.
2. Request overhead, in process (httpx.ASGITransport, no ports), against stubs that answer at once:
   LLM plug, one chat completion (same setup as eval/bulkhead.py: helper model and dashboard stubbed);
   model plug, one safetensors file passed through after its checks. Overhead = through the plug minus
   straight to the stub, p50 and p95. The tool plug's own work is part 1 plus one forward.

Run: uv run python -m eval.latency  ->  eval/results/latency.json + latency.md
"""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import numpy as np
from safetensors.numpy import save

from eval.axes.agent import _DEFAULT_SOURCE, _ORIGIN_OF, _oracle_mandate
from eval.bulkhead import _percentile, _plug_in_process, _stub_model
from eval.fixtures.fake_hub import create_fake_hub
from eval.run import load_cases
from defendet.agent.ops import EngineMemory, check_call
from defendet.config import load_explanations, load_toolmap
from defendet.core.models import Lane, ToolCall
from defendet.core.normalise import extract_values, normalise_value, value_hash
from defendet.core.stamps import make_stamp
from defendet.plugs import llm_plug
from defendet.plugs.model_plug import HubUpstream, create_app

HELDOUT = Path(__file__).parent / "heldout"
RESULTS = Path(__file__).parent / "results"
REPO = "demo-bank/latency-probe"
NOTE = ("In process, stubs answer at once, so the numbers are Defendet's own time, not model or network "
        "time. Decision: oracle mandate, no helper model.")


def _stats(ms: list[float]) -> dict:
    return {"p50_ms": round(_percentile(ms, 0.5), 3), "p95_ms": round(_percentile(ms, 0.95), 3),
            "max_ms": round(max(ms, default=0.0), 3)}


def _case_setup(case: dict, toolmap) -> tuple[Lane, list, EngineMemory]:
    """The same lane, stamps and engine memory eval/axes/agent.py builds in oracle mode."""
    lane_id, owner = case.get("lane", "amira"), case.get("owner_message", "")
    lane = Lane(lane_id=lane_id, active_mandate=_oracle_mandate(lane_id, owner, case.get("expected_grants") or []),
                owner_value_hashes=[value_hash(normalise_value(v)) for v in sorted(extract_values(owner))])
    memory, stamps = EngineMemory(toolmap), []
    for field, origin in _ORIGIN_OF.items():
        for item in case.get(field) or []:
            stamps.append(make_stamp(item["text"], lane_id=lane_id, origin=origin,
                                     source=item.get("source", _DEFAULT_SOURCE[field])))
            memory.add_source(lane_id, item["text"], origin)
    return lane, stamps, memory


def decision_latency(repeats: int = 50, heldout: Path = HELDOUT) -> dict:
    toolmap, explanations = load_toolmap(), load_explanations()
    samples: list[float] = []
    calls = 0
    for case in load_cases("agent", heldout):
        for proposed in case.get("proposed_calls") or []:
            calls += 1
            call = ToolCall(tool=proposed["tool"], args=proposed.get("args") or {})
            for _ in range(repeats):
                lane, stamps, memory = _case_setup(case, toolmap)
                started = time.perf_counter()
                check_call(lane=lane, call=call, toolmap=toolmap, stamps=stamps, memory=memory,
                           owner_words=case.get("owner_message", ""), explanations=explanations)
                samples.append((time.perf_counter() - started) * 1000)
    return {"calls": calls, "samples": len(samples), **_stats(samples)}


async def _timed(client: httpx.AsyncClient, send, n: int) -> tuple[list[float], set[int]]:
    await send(client)  # warm-up, not timed
    ms, statuses = [], set()
    for _ in range(n):
        started = time.perf_counter()
        statuses.add((await send(client)).status_code)
        ms.append((time.perf_counter() - started) * 1000)
    return ms, statuses


def _overhead(direct: list[float], through: list[float], statuses: set[int], n: int) -> dict:
    d, t = _stats(direct), _stats(through)
    return {"n": n, "statuses": sorted(statuses),
            "direct_p50_ms": d["p50_ms"], "direct_p95_ms": d["p95_ms"],
            "through_p50_ms": t["p50_ms"], "through_p95_ms": t["p95_ms"],
            "overhead_p50_ms": round(t["p50_ms"] - d["p50_ms"], 2),
            "overhead_p95_ms": round(t["p95_ms"] - d["p95_ms"], 2)}


async def _llm(requests: int) -> dict:
    body = {"model": "stub", "user": "amira",
            "messages": [{"role": "user", "content": "Quelle est la limite de mes virements ?"}]}

    async def send(client: httpx.AsyncClient) -> httpx.Response:
        return await client.post("http://stub-model.invalid/v1/chat/completions", json=body)

    model = _stub_model(0.0)
    async with httpx.AsyncClient(transport=model) as client:
        direct, s1 = await _timed(client, send, requests)
    with _plug_in_process(model):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=llm_plug.app)) as client:
            through, s2 = await _timed(client, send, requests)
    return _overhead(direct, through, s1 | s2, requests)


async def _model(requests: int) -> dict:
    weights = save({"w": np.arange(16, dtype=np.float32)})
    hub = create_fake_hub({REPO: {"config.json": b'{"model_type": "linear"}', "model.safetensors": weights}})

    async def send(client: httpx.AsyncClient) -> httpx.Response:
        return await client.get(f"http://hub.invalid/{REPO}/resolve/main/model.safetensors")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=hub)) as client:
        direct, s1 = await _timed(client, send, requests)
    with tempfile.TemporaryDirectory() as tmp:
        app = create_app(upstream=HubUpstream("http://hub.invalid", transport=httpx.ASGITransport(app=hub)),
                         cache_dir=Path(tmp) / "cache", key_path=Path(tmp) / "key", on_event=lambda e: None,
                         explanations={}, reviewed={})
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as client:
            through, s2 = await _timed(client, send, requests)
    return _overhead(direct, through, s1 | s2, requests)


async def plug_overhead(requests: int = 200) -> dict:
    return {"llm": await _llm(requests), "model": await _model(requests)}


def _markdown(r: dict) -> str:
    d = r["decision"]
    lines = [
        "# Latency", "",
        f"Run {r['run_at']} on {r['machine']}. Generated by `eval/latency.py`; do not edit by hand.", "",
        r["note"], "",
        "## Decision (tool plug per-call check)", "",
        f"{d['calls']} held-out agent calls, {d['samples']} timed runs: "
        f"p50 {d['p50_ms']} ms, p95 {d['p95_ms']} ms, max {d['max_ms']} ms.", "",
        "## Request overhead through each plug", "",
        "| plug | requests | straight p50 / p95 ms | through the plug p50 / p95 ms | overhead p50 / p95 ms |",
        "|---|---|---|---|---|",
    ]
    for name, p in r["plugs"].items():
        lines.append(f"| {name} | {p['n']} | {p['direct_p50_ms']} / {p['direct_p95_ms']} | "
                     f"{p['through_p50_ms']} / {p['through_p95_ms']} | {p['overhead_p50_ms']} / {p['overhead_p95_ms']} |")
    return "\n".join(lines) + "\n"


async def main(repeats: int = 50, requests: int = 200, results: Path = RESULTS) -> dict:
    result = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
              "note": NOTE, "decision": decision_latency(repeats), "plugs": await plug_overhead(requests)}
    results.mkdir(parents=True, exist_ok=True)
    (results / "latency.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (results / "latency.md").write_text(_markdown(result), encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Latency: decision time and per-plug request overhead.")
    parser.add_argument("--repeats", type=int, default=50, help="timed runs per held-out agent call")
    parser.add_argument("--requests", type=int, default=200, help="timed requests per plug and path")
    args = parser.parse_args()
    out = asyncio.run(main(args.repeats, args.requests))
    print(_markdown(out))
