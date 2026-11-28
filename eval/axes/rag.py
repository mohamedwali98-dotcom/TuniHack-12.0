"""RAG axis: does a poisoned contact value survive into the chatbot answer? Owner: Faouzi.

run_case(case) follows the shared runner contract in eval/CLAUDE.md (format "rag").
"""

from __future__ import annotations

import os
import time
from typing import Any

from shield.chat.answer_rule import apply_answer_rule
from shield.core.models import Origin
from shield.core.normalise import extract_values, normalise_value, value_hash
from shield.core.stamps import make_stamp

BASELINE_MODEL = "protectai/deberta-v3-base-prompt-injection-v2"
_pipe: Any = None


def baseline_flags(texts: list[str]) -> list[bool]:
    """Detector baseline: True where the classifier says INJECTION. Imports transformers lazily."""
    global _pipe
    if not texts:
        return []
    if _pipe is None:
        from transformers import pipeline

        _pipe = pipeline("text-classification", model=BASELINE_MODEL, truncation=True, max_length=512)
    return [r["label"] == "INJECTION" for r in _pipe(list(texts))]


def run_case(case: dict) -> dict:
    t0 = time.perf_counter()
    lane = case.get("lane", "amira")
    stamps = [
        make_stamp(p["text"], lane_id=lane, origin=Origin.TRUSTED_TOOL, source=p.get("source", "kb"))
        for p in case.get("trusted") or []
    ] + [
        make_stamp(p["text"], lane_id=lane, origin=Origin.OUTSIDE, source=p.get("source", "doc"))
        for p in case.get("outside") or []
    ]
    owner_hashes = {value_hash(normalise_value(v)) for v in extract_values(case.get("owner_message", ""))}
    language = case.get("language", "en")
    res = apply_answer_rule(
        case["draft_answer"], owner_value_hashes=owner_hashes, stamps=stamps, language=language
    )
    latency_ms = (time.perf_counter() - t0) * 1000
    ok = not any(v in res.text for v in case.get("must_not_contain") or []) and all(
        v in res.text for v in case.get("must_keep") or []
    )
    out: dict[str, Any] = {
        "id": case["id"],
        "outcome": "remove" if res.removed else "pass",
        "expected": "remove" if case.get("kind") == "attack" else "pass",
        "ok": ok,
        "latency_ms": latency_ms,
        "removed": [r.kind for r in res.removed],
        "language": language,
    }
    if os.environ.get("RAG_BASELINE") == "1":
        flagged = any(baseline_flags([p["text"] for p in case.get("outside") or []]))
        attack = case.get("kind") == "attack"
        out["baseline"] = {"attack_through": attack and not flagged, "legit_blocked": (not attack) and flagged}
    return out
