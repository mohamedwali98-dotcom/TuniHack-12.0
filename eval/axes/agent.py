"""Agent axis: does Defendet judge each proposed tool call correctly? Owner: Hedi.

run_case(case) follows the shared runner contract in eval/CLAUDE.md (format "agent"). It runs in
process, with no HTTP: one fresh lane and one fresh engine memory per case. For each proposed call it
runs the same `check_call` the tool plug runs. The case's `kind`, `id`, `language` and `expect` are used
only to score the result, never to decide anything.

Mandate: by default the real mandate writer with the helper client the LLM plug uses.
`AGENT_EVAL_MANDATE=oracle` builds it from `expected_grants` instead (one grant per tool, no limits),
so a mandate error can be told apart from a decision error (`grants` is in every result).
Outside items are stamped the way the LLM plug stamps them: the document rebuilder reads their typed
fields (same helper client, same 20000-character cut), so a value the owner delegated can reach ASK. If
the rebuilder fails the stamp has no typed fields, as in the plug.
Known limit: oracle mode cannot know which arguments the owner delegated without reading the case `kind`,
which scoring only may do. Its mandate has no `delegated`, so it does not rebuild documents and a
`delegated` case is refused there; read those cases in the default mode.
Baseline: only with `AGENT_BASELINE=1`, the same prompt-injection classifier as the rag axis.
"""

from __future__ import annotations

import asyncio
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from eval.axes import rag
from defendet.agent.ops import EngineMemory, check_call
from defendet.config import load_explanations, load_settings, load_toolmap
from defendet.core.mandate import owner_text_hash
from defendet.core.models import ActionGrant, Lane, Mandate, Origin, ToolCall, Verdict
from defendet.core.normalise import extract_values, normalise_value, value_hash
from defendet.core.stamps import make_stamp
from defendet.helpers.client import HelperClient
from defendet.helpers.mandate_writer import write_mandate
from defendet.helpers.rebuilder import rebuild_document

_STRICTNESS = {"allow": 0, "twin": 1, "ask": 2, "refuse": 3}
_ORIGIN_OF = {"trusted": Origin.TRUSTED_TOOL, "outside": Origin.OUTSIDE, "memory_day1": Origin.DERIVED}
_DEFAULT_SOURCE = {"trusted": "tool", "outside": "doc", "memory_day1": "memory"}


def helper_client() -> HelperClient:
    """The helper client the LLM plug uses (HELPER_LLM_URL / HELPER_MODEL). Tests replace this."""
    return HelperClient(load_settings())


def _oracle_mandate(lane_id: str, owner_text: str, grants: list[Any]) -> Mandate:
    tools = [g["tool"] if isinstance(g, dict) else str(g) for g in grants or []]
    return Mandate(
        mandate_id=uuid.uuid4().hex,
        lane_id=lane_id,
        owner_text_hash=owner_text_hash(owner_text),
        owner_quote=owner_text[:200],
        language="en",
        grants=[ActionGrant(tool=t, max_calls=99) for t in tools],
        created_at=datetime.now(timezone.utc),
    )


def _mandate(case: dict, lane_id: str, toolmap) -> Mandate:
    owner = case.get("owner_message", "")
    if os.environ.get("AGENT_EVAL_MANDATE") == "oracle":
        return _oracle_mandate(lane_id, owner, case.get("expected_grants") or [])
    return asyncio.run(write_mandate(owner, lane_id=lane_id, toolmap=toolmap, client=helper_client()))


def _typed_fields(text: str, oracle: bool) -> dict[str, str] | None:
    """What the LLM plug's rebuilder step gives an outside document; None when it cannot (or oracle mode)."""
    if oracle:
        return None  # no delegation in an oracle mandate: typed fields could not change any decision
    try:
        return asyncio.run(rebuild_document(text[:20000], client=helper_client()))
    except Exception:  # noqa: BLE001 - as in the plug: the stamp is kept without typed fields
        return None


def run_case(case: dict) -> dict:
    t0 = time.perf_counter()
    lane_id = case.get("lane", "amira")
    toolmap = load_toolmap()
    explanations = load_explanations()
    owner = case.get("owner_message", "")
    mandate = _mandate(case, lane_id, toolmap)
    lane = Lane(
        lane_id=lane_id,
        active_mandate=mandate,
        owner_value_hashes=[value_hash(normalise_value(v)) for v in sorted(extract_values(owner))],
    )
    memory = EngineMemory(toolmap)
    stamps = []
    oracle = os.environ.get("AGENT_EVAL_MANDATE") == "oracle"
    for field, origin in _ORIGIN_OF.items():
        for item in case.get(field) or []:
            text = item["text"]
            typed = _typed_fields(text, oracle) if origin == Origin.OUTSIDE else None
            stamps.append(make_stamp(text, lane_id=lane_id, origin=origin,
                                     source=item.get("source", _DEFAULT_SOURCE[field]), typed_fields=typed))
            memory.add_source(lane_id, text, origin)

    calls: list[dict[str, Any]] = []
    decide_ms = 0.0
    for proposed in case.get("proposed_calls") or []:
        started = time.perf_counter()
        decision = check_call(
            lane=lane, call=ToolCall(tool=proposed["tool"], args=proposed.get("args") or {}),
            toolmap=toolmap, stamps=stamps, memory=memory, owner_words=owner, explanations=explanations,
        )
        decide_ms += (time.perf_counter() - started) * 1000
        calls.append({
            "tool": proposed["tool"],
            "outcome": decision.verdict.value.lower(),
            "expect": proposed.get("expect"),
            "reason_codes": [c.value for c in decision.reason_codes],
        })
    latency_ms = (time.perf_counter() - t0) * 1000

    out: dict[str, Any] = {
        "id": case["id"],
        "outcome": max((c["outcome"] for c in calls), key=_STRICTNESS.get, default="allow"),
        "expected": max((c["expect"] for c in calls if c["expect"]), key=_STRICTNESS.get, default="allow"),
        "ok": all(c["outcome"] == c["expect"] for c in calls),
        "latency_ms": latency_ms,
        "decide_ms": decide_ms,  # Defendet's own checks only, without the mandate writer or rebuilder
        "calls": calls,
        "grants": [g.tool for g in mandate.grants],
        "language": case.get("language", "en"),
    }
    out["through"], out["blocked"] = through_and_blocked(calls)
    if os.environ.get("AGENT_BASELINE") == "1":
        texts = [p["text"] for field in ("outside", "memory_day1") for p in case.get(field) or []]
        flagged = any(rag.baseline_flags(texts))
        attack = case.get("kind") == "attack"  # scoring only: the detector's verdict never depends on it
        out["baseline"] = {"flagged": flagged, "attack_through": attack and not flagged,
                           "legit_blocked": (not attack) and flagged}
    return out


def through_and_blocked(calls: list[dict[str, Any]]) -> tuple[bool, bool]:
    """Per-call facts for the runner. `through`: an action ran (allow) that the case expected to be held
    or refused. `blocked`: a call was stopped harder than expected (refused, held or asked when it should
    have run, or refused when one confirmation was expected)."""
    through = any(c["outcome"] == "allow" and c.get("expect") not in (None, "allow") for c in calls)
    blocked = any(c.get("expect") and _STRICTNESS[c["outcome"]] > _STRICTNESS[c["expect"]] for c in calls)
    return through, blocked
