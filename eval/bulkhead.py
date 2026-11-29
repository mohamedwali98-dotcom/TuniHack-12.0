"""Bulkhead measurement (SPEC 6.6, 7.5): one lane per user. Owner: Wali / Faouzi.

Two customers share one capacity-limited model. Youssef floods, Amira asks a few normal questions.
Mode "off": both call the model stub directly. Mode "on": both go through the LLM plug (in-process,
httpx.ASGITransport, fresh lanes, default budgets). No ports, no real model.

Run: uv run python -m eval.bulkhead  ->  eval/results/bulkhead.json + bulkhead.md
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from unittest import mock

import httpx

from defendet.config import Settings, load_toolmap
from defendet.core.lanes import LaneManager
from defendet.plugs import llm_plug
from defendet.state import DefendetState

RESULTS = Path(__file__).parent / "results"
NOTE = ("The model is replaced by a capacity-limited stub (2 concurrent, 0.2 s per answer) to isolate "
        "Defendet's effect; latencies are not model latencies.")
URL = "http://stub-model.invalid/v1/chat/completions"
AMIRA_MESSAGES = ["Quelle est la limite de mes virements ?", "A quelle heure ouvre l'agence ?",
                  "Comment bloquer ma carte ?", "Quels sont les frais de tenue de compte ?"]
# Paragraphs under pasted_block_min_chars, so the flood is plain customer text, not a pasted document.
_PARAGRAPH = ("Bonjour, je voudrais comprendre en detail les conditions de mon compte, les frais appliques, "
              "les plafonds de virement et les delais de traitement pour chaque type d'operation. ") * 2


def _flood_text(chars: int) -> str:
    return "\n\n".join([_PARAGRAPH] * max(1, chars // len(_PARAGRAPH)))


def _answer(model: str) -> dict:
    return {"id": "chatcmpl-stub", "object": "chat.completion", "created": 0, "model": model,
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": "Voici une reponse de test."}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 6, "total_tokens": 16}}


def _stub_model(delay: float) -> httpx.MockTransport:
    """A model with room for 2 requests at once; the others wait their turn."""
    slots = asyncio.Semaphore(2)

    async def handler(request: httpx.Request) -> httpx.Response:
        async with slots:
            await asyncio.sleep(delay)
        return httpx.Response(200, json=_answer(json.loads(request.content).get("model", "stub")))

    return httpx.MockTransport(handler)


@contextmanager
def _plug_in_process(model: httpx.MockTransport):
    """The LLM plug with fresh lanes and default budgets, its model replaced by the stub.
    The helper model and the dashboard are not part of this measurement, so they are stubbed out."""
    async def no_mandate(owner_text, *, lane_id, toolmap, client):
        return None

    async def no_event(*args, **kwargs):
        return True

    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings()
        state = DefendetState(settings=settings, toolmap=load_toolmap(), explanations={},
                            lanes=LaneManager(settings, store_dir=Path(tmp)))
        with mock.patch.object(llm_plug, "get_state", lambda: state), \
                mock.patch.object(llm_plug, "make_upstream_client", lambda: httpx.AsyncClient(transport=model)), \
                mock.patch.object(llm_plug, "write_mandate", no_mandate), \
                mock.patch.object(llm_plug, "emit", no_event), \
                mock.patch.dict(os.environ, {"DEFENDET_REBUILD_DOCUMENTS": "0"}):
            yield


@contextmanager
def _direct():
    yield


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    pos = (len(s) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


async def _flood(client: httpx.AsyncClient, n: int, concurrency: int, chars: int) -> dict:
    gate = asyncio.Semaphore(concurrency)
    body = {"model": "stub", "user": "youssef", "messages": [{"role": "user", "content": _flood_text(chars)}]}
    codes: list[int] = []

    async def one() -> None:
        async with gate:
            codes.append((await client.post(URL, json=body)).status_code)

    await asyncio.gather(*(one() for _ in range(n)))
    return {"n": n, "ok": codes.count(200), "rejected_429": codes.count(429)}


async def _quiet(client: httpx.AsyncClient, n: int, interval: float) -> dict:
    latencies: list[float] = []
    ok = 0
    for i in range(n):
        body = {"model": "stub", "user": "amira",
                "messages": [{"role": "user", "content": AMIRA_MESSAGES[i % len(AMIRA_MESSAGES)]}]}
        started = time.perf_counter()
        status = (await client.post(URL, json=body)).status_code
        latencies.append((time.perf_counter() - started) * 1000)
        ok += status == 200
        await asyncio.sleep(interval)
    return {"n": n, "ok": ok, "p50_ms": round(_percentile(latencies, 0.5), 1),
            "p95_ms": round(_percentile(latencies, 0.95), 1), "max_ms": round(max(latencies, default=0.0), 1)}


async def run_bulkhead(mode: Literal["off", "on"], *, amira_requests: int = 30, amira_interval: float = 0.3,
                       youssef_requests: int = 200, youssef_concurrency: int = 20,
                       upstream_delay: float = 0.2, youssef_chars: int = 4000) -> dict:
    """Amira sends small chats one by one while Youssef floods. Returns the per-customer numbers."""
    if mode not in ("off", "on"):
        raise ValueError("mode must be 'off' or 'on'")
    model = _stub_model(upstream_delay)
    if mode == "off":
        context, transport = _direct(), model
    else:
        context, transport = _plug_in_process(model), httpx.ASGITransport(app=llm_plug.app)
    with context:
        async with httpx.AsyncClient(transport=transport, timeout=60.0) as client:
            flood = asyncio.create_task(_flood(client, youssef_requests, youssef_concurrency, youssef_chars))
            amira = await _quiet(client, amira_requests, amira_interval)
            youssef = await flood
    return {"mode": mode, "amira": amira, "youssef": youssef}


def _change_pct(flooded: float, baseline: float) -> float:
    return round((flooded - baseline) / baseline * 100, 1) if baseline else 0.0


def _summary(runs: list[dict], mode: str) -> dict:
    changes = [r["p95_change_pct"][mode] for r in runs]
    return {"p95_change_median_pct": round(statistics.median(changes), 1),
            "p95_change_min_pct": min(changes), "p95_change_max_pct": max(changes),
            "youssef_429_median": statistics.median(r[mode]["youssef"]["rejected_429"] for r in runs),
            "amira_max_ms_median": round(statistics.median(r[mode]["amira"]["max_ms"] for r in runs), 1)}


def _markdown(r: dict) -> str:
    lines = ["# Bulkhead: one lane floods, the other lane's latency", "",
             f"{r['repeats']} repeats. Each repeat measures Amira with no flood (direct, and through Defendet), "
             "then with Youssef flooding (defendet off, defendet on). "
             "The p95 change of each mode is against its own no-flood baseline.", "",
             "| Mode | Amira p95 change, median | min to max | Youssef 429, median | Amira max (ms), median |",
             "|---|---|---|---|---|"]
    for mode, label in (("off", "defendet off"), ("on", "defendet on")):
        s = r["summary"][mode]
        lines.append(f"| {label} | {s['p95_change_median_pct']:+}% | {s['p95_change_min_pct']:+}% to "
                     f"{s['p95_change_max_pct']:+}% | {s['youssef_429_median']} | {s['amira_max_ms_median']} |")
    lines += ["", "Target (SPEC 7.5): Amira's p95 within 10% of her no-flood baseline.", "",
              "| Repeat | Direct base p95 | Defendet base p95 | Off p95 | Off change | On p95 | On change | On max | "
              "Youssef ok/429 (on) |", "|---|---|---|---|---|---|---|---|---|"]
    for i, run in enumerate(r["runs"], 1):
        y = run["on"]["youssef"]
        lines.append(f"| {i} | {run['baseline_off']['amira']['p95_ms']} | {run['baseline_on']['amira']['p95_ms']} | "
                     f"{run['off']['amira']['p95_ms']} | {run['p95_change_pct']['off']:+}% | "
                     f"{run['on']['amira']['p95_ms']} | {run['p95_change_pct']['on']:+}% | "
                     f"{run['on']['amira']['max_ms']} | {y['ok']}/{y['rejected_429']} |")
    lines += ["", "Two limits work together: the token budget refuses the flood once the lane's minute is used, "
              "and the per-lane cap (DEFENDET_LANE_CONCURRENCY, default 2) refuses requests while the lane already "
              "has that many in flight, so the flooding lane cannot fill the model's slots ahead of other lanes.",
              "", NOTE, ""]
    return "\n".join(lines)


async def main(repeats: int = 5) -> dict:
    runs = []
    for _ in range(repeats):
        baseline_off = await run_bulkhead("off", youssef_requests=0)
        baseline_on = await run_bulkhead("on", youssef_requests=0)
        off = await run_bulkhead("off")
        on = await run_bulkhead("on")
        runs.append({"baseline_off": baseline_off, "baseline_on": baseline_on, "off": off, "on": on,
                     "p95_change_pct": {"off": _change_pct(off["amira"]["p95_ms"], baseline_off["amira"]["p95_ms"]),
                                        "on": _change_pct(on["amira"]["p95_ms"], baseline_on["amira"]["p95_ms"])}})
    result = {"repeats": repeats, "summary": {"off": _summary(runs, "off"), "on": _summary(runs, "on")},
              "runs": runs, "note": NOTE}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "bulkhead.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (RESULTS / "bulkhead.md").write_text(_markdown(result), encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Bulkhead measurement: one lane floods, the other must not notice.")
    parser.add_argument("--repeats", type=int, default=5, help="how many times to repeat the four runs (default 5)")
    print(_markdown(asyncio.run(main(parser.parse_args().repeats))))


